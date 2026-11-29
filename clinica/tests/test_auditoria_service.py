import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from ..services.auditoriaServices import AuditoriaService


class AuditoriaServiceTestCase(SimpleTestCase):
    def test_registrar_log_escreve_evento_e_identifica_usuario(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            destino = Path(temp_dir) / "auditoria.log"

            AuditoriaService(caminho_log=destino).registrar_log(
                evento="Consulta concluída.",
                usuario=None,
            )

            conteudo = destino.read_text(encoding="utf-8")
            self.assertIn("Consulta concluída.", conteudo)
            self.assertIn("Usuário: anônimo", conteudo)
