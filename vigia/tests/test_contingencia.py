"""Pruebas del vigía. Correr desde la raíz del repo: python3 -m unittest discover -s vigia/tests

fixtures/reales/: páginas descargadas de gob.mx/comisionambiental el 2026-12-03 (sin cambios).
fixtures/sinteticos/: escritas a mano para casos raros; NO son boletines reales.
"""

import sys
import unittest
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import contingencia as v  # noqa: E402

REALES = HERE.parent / "fixtures" / "reales"
SINTETICOS = HERE.parent / "fixtures" / "sinteticos"

PRENSA = v.BASE_URL + v.ARTICLE_PREFIX
ACTIVA = PRENSA + "se-activa-contingencia-ambiental-atmosferica-por-ozono-en-la-zona-metropolitana-del-valle-de-mexico-zmvm-442131?idiom=es"
MANTIENE = PRENSA + "se-mantiene-la-fase-i-de-contingencia-ambiental-atmosferica-por-ozono-en-la-zona-metropolitana-del-valle-de-mexico-442165?idiom=es"
CONTINUA = PRENSA + "continua-la-fase-i-de-contingencia-ambiental-atmosferica-por-ozono-en-la-zona-metropolitana-del-valle-de-mexico-442179?idiom=es"
SEPT_CONTINUA = PRENSA + "se-435690?idiom=es"
SEPT_SUSPENDE = PRENSA + "se-435707?idiom=es"
MANTIENE_TARDE = PRENSA + "se-mantiene-la-fase-i-de-contingencia-ambiental-atmosferica-por-ozono-en-la-zona-metropolitana-del-valle-de-mexico-442301?idiom=es"

PAGES = {
    v.LIST_URL: REALES / "lista-prensa-2026-12-03.js",
    ACTIVA: REALES / "442131-se-activa-2026-12-02.html",
    MANTIENE: REALES / "442165-se-mantiene-2026-12-02.html",
    CONTINUA: REALES / "442179-continua-2026-12-03.html",
    SEPT_CONTINUA: REALES / "435690-continua-2026-09-13.html",
    SEPT_SUSPENDE: REALES / "435707-se-suspende-2026-09-13.html",
    MANTIENE_TARDE: REALES / "442301-se-mantiene-tarde-2026-12-03.html",
}


def read(path):
    return Path(path).read_text(encoding="utf-8")


def fake_fetch(pages):
    def fetch(url):
        if url not in pages:
            raise v.VigiaError(f"sin fixture para {url}")
        return read(pages[url])
    return fetch


def mx(text):
    return datetime.fromisoformat(text).replace(tzinfo=v.TZ)


class HistoriaRealTests(unittest.TestCase):
    """Días reales en los que el vigía se quedaba callado (auditoría de la build 38)."""

    def corre(self, now, boletines):
        entries = [v.Entry(mx(when), title, PRENSA + name) for when, title, name in boletines]
        pages = {PRENSA + name: REALES / f"{name}.html" for _, _, name in boletines}
        return v.status_for_today(entries, fake_fetch(pages), now.date())

    ENERO = [("2026-01-09 14:50:00", "SE MANTIENE LA FASE I DE CONTINGENCIA", "416468-se-mantiene-2026-01-09"),
             ("2026-01-09 10:21:00", "CONTINÚA LA FASE I DE CONTINGENCIA", "416428-continua-2026-01-09"),
             ("2026-01-08 16:06:00", "SE ACTIVA CONTINGENCIA", "416383-se-activa-2026-01-08")]

    def test_9_de_enero_2026_anio_sin_de(self):
        for desde in (0, 1, 2):
            hoy = self.corre(mx("2026-01-09 15:00:00"), self.ENERO[desde:])
            self.assertTrue(hoy["active"])
            self.assertEqual(hoy["phase"], 1)
            self.assertNotIn("duda", hoy)

    def test_9_de_enero_2026_se_suspende(self):
        fin = ("2026-01-09 18:20:00", "SE SUSPENDE LA CONTINGENCIA", "se-suspende-2026-01-09")
        self.assertFalse(self.corre(mx("2026-01-09 18:30:00"), [fin] + self.ENERO)["active"])

    def test_24_de_febrero_2023_un_comunicado_que_no_es_boletin(self):
        boletines = [("2023-02-24 14:10:00", "Informan autoridades acciones implementadas por la contingencia", "informan-acciones-2023-02-24"),
                     ("2023-02-24 09:54:00", "Continúa la Fase I de Contingencia", "327540-continua-2023-02-24"),
                     ("2023-02-23 15:30:00", "Se activa contingencia ambiental", "327470-se-activa-2023-02-23")]
        hoy = self.corre(mx("2023-02-24 14:30:00"), boletines)
        self.assertTrue(hoy["active"])
        self.assertIn("duda", hoy)
        # Solo, sin un boletín anterior que nombre el día: sigue siendo duda.
        with self.assertRaises(v.VigiaError):
            self.corre(mx("2023-02-24 14:30:00"), boletines[:1])


class RegionalSinAutosTests(unittest.TestCase):
    """1-ene-2027: contingencia regional por partículas PM10. Solo para a la mitad de los vehículos OFICIALES."""
    NOMBRE = "regional-pm10-2027-01-01"
    CUANDO = "2027-01-01 09:58:00"

    def texto(self):
        return v.article_text(read(REALES / f"{self.NOMBRE}.html"))

    def hoy(self, *extra):
        """El día con el boletín real y, encima, otros más nuevos: (hora, texto)."""
        pages, entries = {}, []
        for i, (hora, texto) in enumerate(extra):
            url = f"{PRENSA}extra-{i}"
            pages[url] = f'<div class="article-body"><p>{texto}</p></div>'
            entries.append(v.Entry(mx(f"2027-01-01 {hora}"), "CONTINGENCIA", url))
        pages[PRENSA + self.NOMBRE] = read(REALES / f"{self.NOMBRE}.html")
        entries.append(v.Entry(mx(self.CUANDO), "SE ACTIVA LA FASE I DE CONTINGENCIA AMBIENTAL REGIONAL", PRENSA + self.NOMBRE))
        entries.sort(key=lambda e: e.published, reverse=True)
        return v.status_for_today(entries, pages.__getitem__, date(2027, 1, 1))

    def test_sin_restriccion_para_particulares_no_avisa_ni_duda(self):
        self.assertEqual(v.classify(self.texto(), mx(self.CUANDO)).kind, "update")
        hoy = self.hoy()
        self.assertFalse(hoy["active"])
        self.assertNotIn("duda", hoy)

    def test_si_mas_tarde_restringe_hoy_si_avisa(self):
        hoy = self.hoy(("15:00:00", "Se activa la Fase II de contingencia. Hoy viernes 1 de enero, deberán suspender su "
                                    "circulación: holograma 2, engomado verde."))
        self.assertTrue(hoy["active"])
        self.assertEqual(hoy["phase"], 2)

    def test_no_borra_las_restricciones_de_otro_boletin_de_hoy(self):
        hoy = self.hoy(("08:00:00", "Continúa la Fase I de contingencia por ozono. Hoy viernes 1 de enero, deberán suspender "
                                    "su circulación: holograma 2, engomado verde."))
        self.assertTrue(hoy["active"])

    def test_si_habla_de_otros_autos_sigue_siendo_duda(self):
        for frase in ("Los vehículos con holograma 2 no podrán circular.",
                      "Se restringe la circulación de vehículos particulares en la zona.",
                      "No circulan los autos con placa terminada en 1.",
                      "Restringir la circulación de vehículos oficiales y de particulares con placa PAR.",
                      "Los automóviles particulares deberán dejar de circular.",
                      "Aplicará el Doble Hoy No Circula."):
            with self.subTest(frase), self.assertRaises(v.VigiaError):
                v.classify(self.texto() + "\n" + frase, mx(self.CUANDO))

    def test_una_que_no_es_regional_sin_restricciones_sigue_siendo_duda(self):
        texto = self.texto().replace("REGIONAL ", "")
        with self.assertRaises(v.VigiaError):
            v.classify(texto, mx(self.CUANDO))


class SeMantieneSinMedidasTests(unittest.TestCase):
    """1-ene-2027, 15:48: "se mantiene la Fase I" sin "y sus medidas" ni nada de vehículos. No cambia nada."""
    ACTIVA, SIGUE = "se-activa-pm-2027-01-01", "se-mantiene-tarde-2027-01-01"

    def estado(self, dia, *extra):
        pages = {PRENSA + n: read(REALES / f"{n}.html") for n in (self.ACTIVA, self.SIGUE)}
        entries = [v.Entry(mx("2027-01-01 15:48:00"), "SE MANTIENE LA FASE I DE CONTINGENCIA", PRENSA + self.SIGUE),
                   v.Entry(mx("2027-01-01 12:15:00"), "SE ACTIVA LA FASE I DE CONTINGENCIA", PRENSA + self.ACTIVA)]
        for i, (hora, texto) in enumerate(extra):
            pages[f"{PRENSA}extra-{i}"] = f'<div class="article-body"><p>{texto}</p></div>'
            entries.insert(0, v.Entry(mx(f"2027-01-01 {hora}"), "CONTINGENCIA", f"{PRENSA}extra-{i}"))
        return v.status_for_today(entries, pages.__getitem__, dia)

    def test_es_actualizacion(self):
        texto = v.article_text(read(REALES / f"{self.SIGUE}.html"))
        self.assertEqual(v.classify(texto, mx("2027-01-01 15:48:00")).kind, "update")

    def test_hoy_sin_aviso_y_manana_con_aviso_sin_duda(self):
        hoy, manana = self.estado(date(2027, 1, 1)), self.estado(date(2027, 1, 2))
        self.assertFalse(hoy["active"])
        self.assertTrue(manana["active"])
        self.assertEqual((manana["phase"], manana["colors"]), (1, ["rojo"]))
        for dia in (hoy, manana):
            self.assertNotIn("duda", dia)

    def test_si_en_la_noche_se_suspende_manana_no_avisa(self):
        self.assertFalse(self.estado(date(2027, 1, 2), ("20:00:00", "Se suspende la contingencia ambiental."))["active"])

    def test_lo_que_no_es_claro_sigue_siendo_duda(self):
        for extra in ("Mañana no circulan los autos con placa 3.", "Se restringe la circulación de particulares.",
                      "Además, se activa la Fase II.", "A las 22 horas concluye la contingencia."):
            with self.subTest(extra), self.assertRaises(v.VigiaError):
                v.classify("Se mantiene la Fase I de contingencia ambiental. " + extra, mx("2027-01-01 15:48:00"))


class ListaTests(unittest.TestCase):
    def test_lee_las_tarjetas_reales(self):
        entries = v.parse_list(read(PAGES[v.LIST_URL]))
        self.assertEqual(len(entries), 9)
        self.assertEqual(entries[0].published, mx("2026-12-03 10:07:00"))
        self.assertEqual(entries[0].url, CONTINUA)
        self.assertTrue(entries[0].title.startswith("CONTINÚA LA FASE I"))
        self.assertEqual([e.url for e in entries if v.is_contingency(e)],
                         [CONTINUA, MANTIENE, ACTIVA, SEPT_SUSPENDE, SEPT_CONTINUA])

    def test_lista_rara_no_trae_tarjetas(self):
        self.assertEqual(v.parse_list(read(SINTETICOS / "lista-rara.js")), [])


class BoletinRealTests(unittest.TestCase):
    def classify(self, url, published):
        return v.classify(v.article_text(read(PAGES[url])), mx(published))

    def test_se_activa_es_para_manana(self):
        b = self.classify(ACTIVA, "2026-12-02 15:26:00")
        self.assertEqual(b.kind, "restriction")
        self.assertEqual(b.restriction_date, date(2026, 12, 3))
        self.assertEqual(b.colors, ["verde"])

    def test_se_mantiene_es_para_manana(self):
        b = self.classify(MANTIENE, "2026-12-02 19:54:00")
        self.assertEqual(b.restriction_date, date(2026, 12, 3))
        self.assertEqual(b.colors, ["verde"])

    def test_continua_es_para_hoy(self):
        b = self.classify(CONTINUA, "2026-12-03 10:07:00")
        self.assertEqual(b.restriction_date, date(2026, 12, 3))
        self.assertEqual(b.colors, ["verde"])

    def test_septiembre_engomado_rosa(self):
        b = self.classify(SEPT_CONTINUA, "2026-09-13 09:47:00")
        self.assertEqual(b.restriction_date, date(2026, 9, 13))
        self.assertEqual(b.colors, ["rosa"])

    def test_se_suspende(self):
        b = self.classify(SEPT_SUSPENDE, "2026-09-13 15:45:00")
        self.assertEqual(b.kind, "suspension")

    def test_bajar_de_fase_ii_a_fase_i_no_es_suspension(self):
        text = ("Se suspende la Fase II y continúa la Fase I de contingencia ambiental. "
                "Hoy jueves 3 de diciembre, deberán suspender su circulación: engomado verde, placa 1.")
        b = v.classify(text, mx("2026-12-03 08:00:00"))
        self.assertEqual((b.kind, b.phase), ("restriction", 1))
        self.assertEqual(v.classify("Se suspende la Fase I de contingencia ambiental.", mx("2026-12-03 08:00:00")).kind, "suspension")

    def test_las_exenciones_no_cuentan_como_colores(self):
        # El boletín real dice en Exenciones "engomado diferente al color verde": no debe sumar nada raro.
        text = v.article_text(read(PAGES[ACTIVA]))
        self.assertIn("diferente al color verde", text)
        self.assertEqual(v.classify(text, mx("2026-12-02 15:26:00")).colors, ["verde"])


class BoletinSinteticoTests(unittest.TestCase):
    def classify(self, name, published="2026-12-04 09:00:00"):
        return v.classify(v.article_text(read(SINTETICOS / name)), mx(published))

    def test_dos_colores(self):
        self.assertEqual(self.classify("rosa-y-rojo.html").colors, ["rosa", "rojo"])

    def test_color_desconocido_sale_sin_colores(self):
        b = self.classify("color-desconocido.html")
        self.assertEqual(b.kind, "restriction")
        self.assertIsNone(b.colors)

    def test_sin_fecha_es_error(self):
        with self.assertRaises(v.VigiaError):
            self.classify("sin-fecha.html")

    def test_fecha_incoherente_es_error(self):
        with self.assertRaises(v.VigiaError):
            self.classify("fecha-incoherente.html")

    def test_sin_anio_en_fin_de_anio(self):
        text = "Contingencia. Mañana viernes 1 de enero, deberán suspender su circulación: engomado amarillo."
        b = v.classify(text, mx("2026-12-31 20:00:00"))
        self.assertEqual(b.restriction_date, date(2027, 1, 1))
        self.assertEqual(b.colors, ["amarillo"])

    def test_tres_colores_con_comas(self):
        text = "Hoy jueves 3 de diciembre, deberán suspender su circulación: engomados rosa, rojo y azul, placa 1."
        self.assertEqual(v.classify(text, mx("2026-12-03 08:00:00")).colors, ["rosa", "rojo", "azul"])

    def test_engomado_que_no_se_entiende_sale_sin_colores(self):
        text = ("Hoy jueves 3 de diciembre, deberán suspender su circulación: engomado verde, placa 1; "
                "y los de engomado según su terminación.")
        self.assertIsNone(v.classify(text, mx("2026-12-03 08:00:00")).colors)


class FaseTests(unittest.TestCase):
    def test_fase_ii_activa(self):
        text = v.article_text(read(SINTETICOS / "fase2-activa.html"))
        self.assertEqual(v.classify(text, mx("2026-12-02 15:26:00")).phase, 2)

    def test_fase_i_activacion_real(self):
        text = v.article_text(read(PAGES[ACTIVA]))
        self.assertEqual(v.classify(text, mx("2026-12-02 15:26:00")).phase, 1)

    def test_fase_ii_continua(self):
        text = v.article_text(read(SINTETICOS / "fase2-continua.html"))
        self.assertEqual(v.classify(text, mx("2026-12-03 10:07:00")).phase, 2)

    def test_fase_i_real(self):
        text = v.article_text(read(PAGES[CONTINUA]))
        self.assertEqual(v.classify(text, mx("2026-12-03 10:07:00")).phase, 1)

    def test_fase_i_no_se_confunde_con_ii_ni_al_reves(self):
        hoy = "Hoy jueves 3 de diciembre, deberán suspender su circulación: engomado verde."
        self.assertEqual(v.classify("Continúa la Fase I. " + hoy, mx("2026-12-03 08:00:00")).phase, 1)
        self.assertEqual(v.classify("Continúa la Fase II. " + hoy, mx("2026-12-03 08:00:00")).phase, 2)
        self.assertEqual(v.classify("Continúa la fase 2. " + hoy, mx("2026-12-03 08:00:00")).phase, 2)

    def test_fase_solo_de_anuncios_claros(self):
        hoy = " Hoy jueves 3 de diciembre, deberán suspender su circulación: engomado verde."
        fase = lambda text: v.classify(text + hoy, mx("2026-12-03 08:00:00")).phase
        # Sin anuncio: menciones sueltas de otras fases no cuentan.
        self.assertIsNone(fase("Las motos están exentas de la fase i, aplica fase ii para holograma 2."))
        # Un anuncio negado no cuenta.
        self.assertEqual(fase("No se activa la fase ii. Continúa la fase i."), 1)
        # (un "se suspende la fase" en el encabezado ya lo atrapa classify como suspensión; aquí va más abajo)
        self.assertEqual(v._phase(v.normalize("Se suspende la fase ii. Se mantiene la fase i.")), 1)

    def test_sin_fase_es_none(self):
        text = "Contingencia. Hoy jueves 3 de diciembre, deberán suspender su circulación: engomado verde."
        self.assertIsNone(v.classify(text, mx("2026-12-03 08:00:00")).phase)

    def test_hoy_con_fase_ii(self):
        pages = {v.LIST_URL: REALES / "lista-prensa-2026-12-03.js", CONTINUA: SINTETICOS / "fase2-continua.html"}
        result = v.status_for_today(v.parse_list(read(pages[v.LIST_URL])), fake_fetch(pages), date(2026, 12, 3))
        self.assertTrue(result["active"])
        self.assertEqual(result["phase"], 2)

    def test_suspension_no_lleva_fase(self):
        result = v.status_for_today(v.parse_list(read(PAGES[v.LIST_URL])), fake_fetch(PAGES), date(2026, 9, 13))
        self.assertFalse(result["active"])
        self.assertIsNone(result["phase"])


class HoyTests(unittest.TestCase):
    """Con la lista real del 2026-12-03 (10:07) y sus comunicados."""

    def run_for(self, today, pages=PAGES):
        return v.status_for_today(v.parse_list(read(pages[v.LIST_URL])), fake_fetch(pages), today)

    def test_3_de_diciembre_hay_doble_hoy_no_circula(self):
        result = self.run_for(date(2026, 12, 3))
        self.assertEqual(result, {"version": 1, "date": "2026-12-03", "active": True, "colors": ["verde"],
                                  "phase": 1, "bulletinURL": CONTINUA})

    def test_2_de_diciembre_no_habia_restricciones(self):
        # Ese día se activó la contingencia a las 15:26, pero las restricciones eran para el 3.
        result = self.run_for(date(2026, 12, 2))
        self.assertFalse(result["active"])
        self.assertIsNone(result["colors"])

    def test_4_de_diciembre_sin_boletin_nuevo_no_hay_aviso(self):
        result = self.run_for(date(2026, 12, 4))
        self.assertFalse(result["active"])

    def test_dia_normal_sin_comunicados_recientes(self):
        result = self.run_for(date(2026, 12, 20))
        self.assertEqual(result["active"], False)
        self.assertEqual(result["bulletinURL"], v.LIST_URL)

    def test_septiembre_13_la_suspension_quita_el_aviso(self):
        # La suspensión (15:45) es más nueva que el "Hoy domingo 13" (9:47): ya no se avisa.
        self.assertFalse(self.run_for(date(2026, 9, 13))["active"])

    def test_3_de_diciembre_tarde_la_actualizacion_no_quita_el_aviso(self):
        # A las 15:19 salió "se mantiene la Fase I … y sus medidas" sin fecha ni lista: se usa el de las 10:07.
        pages = dict(PAGES)
        pages[v.LIST_URL] = REALES / "lista-prensa-2026-12-03-tarde.js"
        result = self.run_for(date(2026, 12, 3), pages)
        self.assertTrue(result["active"])
        self.assertEqual(result["bulletinURL"], CONTINUA)

    def test_actualizacion_de_la_tarde_es_update(self):
        bulletin = v.classify(v.article_text(read(PAGES[MANTIENE_TARDE])), mx("2026-12-03 15:19:00"))
        self.assertEqual(bulletin.kind, "update")

    def test_septiembre_13_antes_de_la_suspension(self):
        pages = dict(PAGES)
        pages[v.LIST_URL] = SINTETICOS / "lista-sept-manana.js"
        result = self.run_for(date(2026, 9, 13), pages)
        self.assertTrue(result["active"])
        self.assertEqual(result["colors"], ["rosa"])
        self.assertEqual(result["bulletinURL"], SEPT_CONTINUA)


class RunTests(unittest.TestCase):
    def test_lista_rara_publica_error(self):
        def fetch(url):
            return read(SINTETICOS / "lista-rara.js")
        payload, ok = v.run(mx("2026-12-03 06:00:00"), fetch)
        self.assertFalse(ok)
        self.assertFalse(payload["active"])
        self.assertIn("error", payload)
        self.assertEqual(payload["date"], "2026-12-03")
        self.assertEqual(payload["checkedAt"], "2026-12-03T06:00:00-06:00")

    def test_sin_internet_publica_error(self):
        def fetch(url):
            raise v.VigiaError("sin red")
        payload, ok = v.run(mx("2026-12-03 06:00:00"), fetch)
        self.assertFalse(ok)
        self.assertEqual(payload["error"], "sin red")

    def test_la_caida_de_gob_mx_se_distingue_de_un_boletin_dudoso(self):
        def caido(url):
            raise v.SinConexion("no pude descargar")
        payload, _ = v.run(mx("2026-12-03 06:00:00"), caido)
        self.assertTrue(payload["sinConexion"])
        pages = dict(PAGES)
        pages[CONTINUA] = SINTETICOS / "sin-fecha.html"
        payload, _ = v.run(mx("2026-12-03 06:00:00"), fake_fetch(pages))
        self.assertNotIn("sinConexion", payload)

    def test_boletin_dudoso_no_borra_el_aviso_que_ya_estaba_bien(self):
        pages = dict(PAGES)
        pages[CONTINUA] = SINTETICOS / "sin-fecha.html"
        payload, ok = v.run(mx("2026-12-03 06:00:00"), fake_fetch(pages))
        self.assertFalse(ok)   # la corrida sale en rojo y llega el correo
        self.assertTrue(payload["active"])
        self.assertIn("duda", payload)
        self.assertNotIn("error", payload)

    def test_todo_bien(self):
        payload, ok = v.run(mx("2026-12-03 06:30:00"), fake_fetch(PAGES))
        self.assertTrue(ok)
        self.assertTrue(payload["active"])
        self.assertNotIn("error", payload)

    def test_solo_sigue_enlaces_de_la_came(self):
        with self.assertRaises(v.VigiaError):
            v.fetch_url("https://ejemplo.com/boletin")


if __name__ == "__main__":
    unittest.main()
