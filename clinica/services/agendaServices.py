from pathlib import Path
from datetime import datetime
from django.db import transaction
from django.utils import timezone
from ..models import (
    UsuarioClinica,
    Medico,
    Paciente,
    Consulta,
    StatusConsulta,
)
from .auditoriaServices import AuditoriaService
from .prontuarioServices import ProntuarioService


class AgendaService:
    """
    Camada de serviço responsável pelas regras operacionais de agendamento,
    cancelamento e consulta da agenda médica com controle RBAC.
    """
    
    def __init__(self, auditoria_service=None, caminho_log: str = "logs.log"):
        self.auditoria = auditoria_service or AuditoriaService()
        self.caminho_log = Path(caminho_log)
        self.prontuario_service = ProntuarioService(auditoria_service=self.auditoria)

    def _exigir_permissao(
        self,
        ator: UsuarioClinica,
        permissao: str | list[str],
        acao_descrita: str,
    ) -> None:
        permissoes = [permissao] if isinstance(permissao, str) else permissao
        if not ator or not all(ator.validar_acesso(item) for item in permissoes):
            self.auditoria.registrar_log(
                evento=f"ACESSO NEGADO ({', '.join(permissoes)}) ao tentar: {acao_descrita}",
                usuario=ator,
            )
            raise PermissionError(
                f"O usuário não possui a permissão '{permissao}' para {acao_descrita}."
            )
        
    def _resolver_medico(self, usuario: UsuarioClinica | Medico) -> Medico:
        if isinstance(usuario, Medico):
            return usuario
        if usuario.cargo == UsuarioClinica.TipoCargo.MEDICO:
            return Medico.objects.get(pk=usuario.pk)
        raise ValueError("O usuário informado não possui perfil de médico.")

    def obter_medico(self, usuario: UsuarioClinica, medico_id: int) -> Medico:
        self._exigir_permissao(usuario, "consulta:agendar", "selecionar médico para consulta")
        return Medico.objects.get(pk=medico_id, cargo=UsuarioClinica.TipoCargo.MEDICO, is_active=True)

    def listar_medicos(self, usuario: UsuarioClinica):
        self._exigir_permissao(usuario, "consulta:agendar", "listar médicos para agendamento")
        return Medico.objects.filter(
            cargo=UsuarioClinica.TipoCargo.MEDICO,
            is_active=True
        ).order_by("nome")

    def agendar_consulta(
        self,
        usuario: UsuarioClinica,
        paciente: Paciente,
        medico: UsuarioClinica | Medico,
        data_hora: datetime,
        observacoes_recepcao: str | None = None,
    ) -> Consulta:
        self._exigir_permissao(usuario, "consulta:agendar", "agendar consulta")

        if data_hora <= timezone.now():
            raise ValueError("Não é possível agendar consultas em datas ou horários passados.")

        medico_obj = self._resolver_medico(medico)

        conflito = Consulta.objects.filter(
            medico=medico_obj,
            data_hora=data_hora,
            status=StatusConsulta.AGENDADA,
        ).exists()
        if conflito:
            raise ValueError("O médico já possui uma consulta agendada neste horário.")

        consulta = Consulta(
            paciente=paciente,
            medico=medico_obj,
            data_hora=data_hora,
            observacoes_recepcao=observacoes_recepcao,
            status=StatusConsulta.AGENDADA,
        )
        consulta.save()

        self.auditoria.registrar_log(
            evento=(
                f"Consulta agendada para o médico '{medico_obj.username}' no horário {data_hora}."
            ),
            usuario=usuario,
        )

        return consulta

    def cancelar_consulta(
        self,
        usuario: UsuarioClinica,
        consulta: Consulta,
        motivo: str = "",
    ) -> Consulta:
        self._exigir_permissao(usuario, "consulta:cancelar", "cancelar consulta")

        if consulta.status == StatusConsulta.REALIZADA:
            raise ValueError("Não é possível cancelar uma consulta já realizada.")

        consulta.status = StatusConsulta.CANCELADA
        consulta.observacoes_recepcao = f"Consulta cancelada. Motivo: {motivo}"
        consulta.save(update_fields=["status", "observacoes_recepcao"])
        self.auditoria.registrar_log(
            evento=(
                f"Consulta #{consulta.pk} cancelada pelo usuário '{usuario.username}'. "
                f"Motivo: {motivo}"
            ),
            usuario=usuario,
        )
        return consulta

    def listar_agenda_medico(
        self,
        usuario: UsuarioClinica,
        medico: UsuarioClinica | Medico,
    ):
        self._exigir_permissao(usuario, "consulta:visualizar", "visualizar agenda")

        medico_obj = self._resolver_medico(medico)
        return Consulta.objects.filter(medico=medico_obj).order_by("data_hora")

    def concluir_atendimento(
        self,
        usuario: UsuarioClinica,
        consulta: Consulta,
        diagnostico: str,
        prescricao: str,
    ) -> Consulta:
        self._exigir_permissao(
            usuario, 
            ["consulta:concluir", "prontuario:escrever"], 
            f"concluir atendimento da consulta #{consulta.pk}"
        )

        medico_obj = self._resolver_medico(usuario)

        if consulta.medico_id != medico_obj.pk:
            raise PermissionError("Apenas o médico responsável pela consulta pode finalizá-la.")

        if consulta.status != StatusConsulta.AGENDADA:
            raise ValueError("Apenas consultas agendadas podem ser concluídas.")

        with transaction.atomic():
            consulta.status = StatusConsulta.REALIZADA
            consulta.save(update_fields=["status"])
            if consulta.paciente and consulta.paciente.prontuario:
                self.prontuario_service.registrar_atendimento(
                    usuario=usuario,
                    prontuario=consulta.paciente.prontuario,
                    diagnostico=diagnostico,
                    prescricao=prescricao,
                )

        self.auditoria.registrar_log(
            evento=(
                f"Consulta #{consulta.pk} concluída pelo médico '{medico_obj.username}'. "
                f"Diagnóstico: {diagnostico}. Prescrição: {prescricao}."
            ),
            usuario=usuario,
        )
        return consulta

    def get_resumo_administrativo_consulta(
        self,
        usuario: UsuarioClinica,
        consulta: Consulta,
    ) -> str:
        self._exigir_permissao(
            usuario, 
            "consulta:visualizar", 
            f"visualizar resumo administrativo da consulta #{consulta.pk}"
        )

        return (
            f"Consulta ID: {consulta.id} | Paciente: {consulta.paciente.nome} | "
            f"Médico: {consulta.medico.nome} | Status: {consulta.status}"
        )

    def obter_consulta(
        self,
        usuario: UsuarioClinica,
        consulta_id: int,
        medico=None,
        permissao: str = "consulta:visualizar",
    ) -> Consulta:
        """Busca uma consulta após validar permissão de visualização."""
        self._exigir_permissao(usuario, permissao, "visualizar consulta")
        filtros = {"pk": consulta_id}
        if medico is not None:
            filtros["medico"] = medico
        return Consulta.objects.select_related(
            "paciente", "paciente__prontuario", "medico"
        ).get(**filtros)

    def listar_consultas(self, usuario: UsuarioClinica, medico=None):
        permissoes = usuario.obter_permissoes() if usuario else set()
        permissao = "consulta:visualizar" if "consulta:visualizar" in permissoes else "consulta:agendar"
        self._exigir_permissao(usuario, permissao, "listar consultas")
        if medico is not None:
            self._exigir_permissao(
                usuario,
                "prontuario:ler",
                "visualizar prontuários dos pacientes da agenda",
            )
        consultas = Consulta.objects.select_related("paciente", "medico")
        if medico is not None:
            consultas = consultas.filter(medico=medico)
        return consultas.order_by("-data_hora")

    def get_detalhamento_consulta(
        self,
        usuario: UsuarioClinica,
        consulta: Consulta,
    ) -> dict:
        self._exigir_permissao(
            usuario, 
            "consulta:visualizar", 
            f"visualizar detalhamento da consulta #{consulta.pk}"
        )

        self._exigir_permissao(
            usuario,
            "prontuario:ler",
            f"visualizar detalhamento do prontuário do paciente da consulta #{consulta.pk}"
        )

        self.auditoria.registrar_log(
            evento=(
                f"Detalhamento da consulta #{consulta.pk} visualizado pelo usuário '{usuario.username}'."
            ),
            usuario=usuario,
        )

        return {
            "id": consulta.id,
            "paciente": {
                "nome": consulta.paciente.nome,
                "cpf": consulta.paciente.cpf,
                "telefone": consulta.paciente.telefone,
                "prontuario": {
                    "id": consulta.paciente.prontuario.id if consulta.paciente.prontuario else None,
                    "historico": consulta.paciente.prontuario.historico_diagnosticos if consulta.paciente.prontuario else None,
                    "alergias": consulta.paciente.prontuario.alergias if consulta.paciente.prontuario else None
                } if consulta.paciente.prontuario else None,
            },
            "medico": {
                "nome": consulta.medico.nome,
                "especialidade": consulta.medico.especialidade,
            },
            "data_hora": consulta.data_hora.isoformat(),
            "observacoes_recepcao": consulta.observacoes_recepcao,
            "status": consulta.status,
        }
