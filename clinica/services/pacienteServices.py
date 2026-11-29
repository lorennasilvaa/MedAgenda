from django.db import transaction

from ..models import Paciente, Prontuario, UsuarioClinica
from .auditoriaServices import AuditoriaService


class PacienteService:
    """Regras de cadastro, consulta e listagem de pacientes."""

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

    def cadastrar_paciente(
        self,
        usuario: UsuarioClinica,
        nome: str,
        cpf: str,
        telefone: str = "",
    ) -> Paciente:
        self._exigir_permissao(usuario, "paciente:cadastrar", "cadastrar paciente")

        if Paciente.objects.filter(cpf=cpf).exists():
            raise ValueError("Já existe um paciente cadastrado com este CPF.")

        with transaction.atomic():
            prontuario = Prontuario.objects.create()
            paciente = Paciente.objects.create(
                nome=nome,
                cpf=cpf,
                telefone=telefone,
                prontuario=prontuario,
            )

        self.auditoria.registrar_log(
            evento=f"Paciente '{nome}' cadastrado com CPF '{cpf}'.",
            usuario=usuario,
        )
        return paciente

    def obter_paciente(self, usuario: UsuarioClinica, paciente_id: int) -> Paciente:
        self._exigir_permissao(
            usuario, "consulta:agendar", "selecionar paciente para consulta"
        )
        return Paciente.objects.get(pk=paciente_id)

    def listar_pacientes(self, usuario: UsuarioClinica):
        self._exigir_permissao(
            usuario, "consulta:agendar", "listar pacientes para agendamento"
        )
        return Paciente.objects.all().order_by("nome")
