import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publicar import con_latido, debe_publicar  # noqa: E402

AHORA = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)
BASE = {"version": 1, "date": "2026-12-04", "active": True, "checkedAt": "2026-12-04T07:27:18-06:00"}


class PublicarTests(unittest.TestCase):
    def test_cambio_real_publica(self):
        self.assertTrue(debe_publicar(BASE, {**BASE, "active": False}, AHORA))

    def test_solo_checkedAt_reciente_no_publica(self):
        self.assertFalse(debe_publicar(BASE, {**BASE, "checkedAt": "2026-12-04T11:57:00-06:00"}, AHORA))

    def test_latido_tras_24_horas(self):
        viejo = {**BASE, "checkedAt": "2026-12-03T07:00:00-06:00"}
        self.assertTrue(debe_publicar(viejo, {**viejo, "checkedAt": "x"}, AHORA))

    def test_con_contingencia_el_latido_es_cada_3_horas(self):
        activo = con_latido(BASE)
        self.assertEqual(activo["beatHours"], 3)
        self.assertTrue(debe_publicar(activo, activo, AHORA))  # 07:27 -> 12:00: 4 h 33 min
        reciente = {**activo, "checkedAt": "2026-12-04T09:30:00-06:00"}
        self.assertFalse(debe_publicar(reciente, activo, AHORA))

    def test_sin_contingencia_no_promete_latido(self):
        tranquilo = {**BASE, "active": False}
        self.assertNotIn("beatHours", con_latido(tranquilo))
        self.assertFalse(debe_publicar(tranquilo, con_latido(tranquilo), AHORA))

    def test_si_gob_mx_se_cae_se_queda_el_aviso_de_hoy(self):
        activo = con_latido({**BASE, "phase": 1})
        caido = {**BASE, "active": False, "phase": None, "error": "no pude descargar", "sinConexion": True}
        self.assertFalse(debe_publicar(activo, caido, AHORA))
        # Un boletín que no se entiende sí quita el aviso (mejor no avisar que avisar mal).
        duda = {k: v for k, v in caido.items() if k != "sinConexion"}
        self.assertTrue(debe_publicar(activo, duda, AHORA))
        # Y el de ayer no se queda.
        self.assertTrue(debe_publicar({**activo, "date": "2026-12-03"}, caido, AHORA))
        self.assertTrue(debe_publicar({**activo, "error": "x"}, caido, AHORA))

    def test_sin_archivo_publica(self):
        self.assertTrue(debe_publicar({}, BASE, AHORA))

    def test_checkedAt_ilegible_publica(self):
        self.assertTrue(debe_publicar({**BASE, "checkedAt": "debug"}, BASE, AHORA))


if __name__ == "__main__":
    unittest.main()
