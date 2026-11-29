from ..models import Prontuario, UsuarioClinica
from .auditoriaServices import AuditoriaService


class ProntuarioService:
    """Regras de leitura e escrita dos dados clínicos do prontuário."""

    def __init__(self, auditoria_service=None):
        self.auditoria = auditoria_service or AuditoriaService()

    def _exigir_permissao(self, usuario, permissao: str, acao: str) -> None:
        if not usuario or not usuario.validar_acesso(permissao):
            self.auditoria.registrar_log(
                evento=f"ACESSO NEGADO ({permissao}) ao tentar: {acao}",
                usuario=usuario,
            )
            raise PermissionError(
                f"O usuário não possui a permissão '{permissao}' para {acao}."
            )

    def adicionar_alergia(
        self,
        usuario: UsuarioClinica,
        prontuario_id,
        alergia: str,
    ) -> Prontuario:
        self._exigir_permissao(
            usuario, "prontuario:escrever", "cadastrar alergia no prontuário"
        )
        prontuario = Prontuario.objects.get(pk=prontuario_id)
        alergia = (alergia or "").strip()

        if alergia and alergia not in prontuario.alergias:
            prontuario.alergias.append(alergia)
            prontuario.save(update_fields=["alergias"])
            paciente = getattr(prontuario, "paciente", None)
            self.auditoria.registrar_log(
                evento=(
                    f"Alergia '{alergia}' cadastrada no prontuário "
                    f"do paciente '{paciente.nome if paciente else 'não identificado'}'."
                ),
                usuario=usuario,
            )
        return prontuario

    def registrar_atendimento(
        self,
        usuario: UsuarioClinica,
        prontuario: Prontuario,
        diagnostico: str,
        prescricao: str,
    ) -> Prontuario:
        self._exigir_permissao(
            usuario, "prontuario:escrever", "registrar atendimento no prontuário"
        )
        if diagnostico:
            prontuario.historico_diagnosticos.append(diagnostico)
        if prescricao:
            prontuario.prescricoes.append(prescricao)
        prontuario.save(update_fields=["historico_diagnosticos", "prescricoes"])
        return prontuario
