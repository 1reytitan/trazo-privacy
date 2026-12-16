import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import verificacion  # noqa: E402


PAGINA_1 = '<a href="/gaceta/programa-verificacion-2027-1.pdf">Programa de Verificación primer semestre 2027</a>'
PAGINA_2 = PAGINA_1 + '<a href="/gaceta/aviso-prorroga.pdf">Aviso de prórroga</a>'


class HuellaTests(unittest.TestCase):
    def test_misma_pagina_misma_huella(self):
        self.assertEqual(verificacion.huella(PAGINA_1), verificacion.huella(PAGINA_1 + "  \n"))

    def test_enlace_nuevo_cambia_la_huella(self):
        self.assertNotEqual(verificacion.huella(PAGINA_1), verificacion.huella(PAGINA_2))

    def test_solo_cuentan_enlaces_de_verificacion(self):
        ruido = PAGINA_1 + '<a href="/noticias/otra-cosa">Feria</a>'
        self.assertEqual(verificacion.huella(PAGINA_1), verificacion.huella(ruido))

    def test_enlaces_extraidos(self):
        self.assertEqual(verificacion.enlaces(PAGINA_2),
                         ["/gaceta/aviso-prorroga.pdf", "/gaceta/programa-verificacion-2027-1.pdf"])


class EnlacesTests(unittest.TestCase):
    def test_comillas_simples(self):
        html = "<a href='/gaceta/programa-verificacion.pdf'>Verificación</a>"
        self.assertEqual(verificacion.enlaces(html), ["/gaceta/programa-verificacion.pdf"])

    def test_decodifica_amp(self):
        html = '<a href="/doc?a=1&amp;b=2">Verificación</a>'
        self.assertEqual(verificacion.enlaces(html), ["/doc?a=1&b=2"])

    def test_programa_solo_no_basta(self):
        html = '<a href="/programas/programa/otro">Programa de áreas verdes</a>'
        self.assertEqual(verificacion.enlaces(html), [])


class MainTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.estado = os.path.join(self.dir.name, "estado.json")

    def correr(self, html):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            verificacion.main(self.estado, fetch=lambda: html)
        return out.getvalue().strip()

    def test_primera_vez_guarda_base(self):
        self.assertEqual(self.correr(PAGINA_1), "SIN_CAMBIO")
        with open(self.estado, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["huella"], verificacion.huella(PAGINA_1))

    def test_cambio_se_avisa(self):
        self.correr(PAGINA_1)
        self.assertEqual(self.correr(PAGINA_2), "CAMBIO")

    def test_error_de_pagina_no_toca_estado(self):
        self.correr(PAGINA_1)
        antes = open(self.estado, encoding="utf-8").read()

        def falla():
            raise OSError("sin red")
        with self.assertRaises(OSError):
            verificacion.main(self.estado, fetch=falla)
        self.assertEqual(open(self.estado, encoding="utf-8").read(), antes)

    def test_cero_enlaces_falla_y_no_toca_estado(self):
        self.correr(PAGINA_1)
        antes = open(self.estado, encoding="utf-8").read()
        with self.assertRaises(RuntimeError):
            verificacion.main(self.estado, fetch=lambda: "<html>Error 403</html>")
        self.assertEqual(open(self.estado, encoding="utf-8").read(), antes)

    def test_cero_enlaces_sin_estado_no_lo_crea(self):
        with self.assertRaises(RuntimeError):
            verificacion.main(self.estado, fetch=lambda: "<html></html>")
        self.assertFalse(os.path.exists(self.estado))


if __name__ == "__main__":
    unittest.main()
