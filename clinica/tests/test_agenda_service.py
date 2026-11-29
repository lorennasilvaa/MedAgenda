from unittest.mock import Mock

from django.test import TestCase
from django.utils import timezone

from ..models import (
    Medico,
    Paciente,
    Prontuario,
    Consulta,
    Recepcionista,
    StatusConsulta,
    UsuarioClinica,
)
from ..services.agendaServices import AgendaService


class AgendaServiceTestCase(TestCase):
    def setUp(self):
        self.auditoria = Mock()
        self.agenda = AgendaService(auditoria_service=self.auditoria)
        self.medico = Medico.objects.create_user(
            username="drhouse",
            password="password123",
            nome="Dr. House",
            cpf="111.111.111-11",
            crm="12345-SP",
        )
        self.recepcionista = Recepcionista.objects.create_user(
            username="carmem",
            password="password123",
            nome="Carmem Recepção",
            cpf="222.222.222-22",
        )
        self.usuario_base = UsuarioClinica.objects.create_user(
            username="base_user",
            password="123",
            nome="Usuário Base",
            cpf="444.444.444-44",
        )
        self.prontuario = Prontuario.objects.create()
        self.paciente = Paciente.objects.create(
            nome="Carlos Silva",
            cpf="333.333.333-33",
            telefone="(11) 98888-7777",
            prontuario=self.prontuario,
        )

    def agendar(self, data_hora=None, medico=None, usuario=None):
        return self.agenda.agendar_consulta(
            usuario=usuario or self.recepcionista,
            paciente=self.paciente,
            medico=medico or self.medico,
            data_hora=data_hora or timezone.now() + timezone.timedelta(days=1),
            observacoes_recepcao="Paciente com diabetes.",
        )

    def test_agendar_consulta_salva_dados_e_registra_log(self):
        data_hora = timezone.now() + timezone.timedelta(days=1)
        consulta = self.agendar(data_hora=data_hora)

        self.assertEqual(consulta.status, StatusConsulta.AGENDADA)
        self.assertEqual(consulta.paciente, self.paciente)
        self.assertEqual(consulta.medico, self.medico)
        self.assertEqual(consulta.data_hora, data_hora)
        self.assertEqual(consulta.observacoes_recepcao, "Paciente com diabetes.")
        self.auditoria.registrar_log.assert_called_once()

    def test_agendar_consulta_com_usuario_base_e_negado_e_auditado(self):
        with self.assertRaises(PermissionError):
            self.agendar(usuario=self.usuario_base)

        self.auditoria.registrar_log.assert_called_once()
        self.assertIn("ACESSO NEGADO", self.auditoria.registrar_log.call_args.kwargs["evento"])

    def test_agendar_consulta_no_passado_e_rejeitado(self):
        with self.assertRaisesMessage(ValueError, "datas ou horários passados"):
            self.agendar(data_hora=timezone.now() - timezone.timedelta(days=1))

    def test_nao_permite_conflito_de_horario_para_o_mesmo_medico(self):
        data_hora = timezone.now() + timezone.timedelta(days=1)
        self.agendar(data_hora=data_hora)

        with self.assertRaisesMessage(ValueError, "já possui uma consulta"):
            self.agendar(data_hora=data_hora)

    def test_permite_mesmo_horario_para_medicos_diferentes(self):
        outro_medico = Medico.objects.create_user(
            username="outro_medico",
            password="password123",
            nome="Dra. Outra",
            cpf="555.555.555-55",
            crm="54321-SP",
        )
        data_hora = timezone.now() + timezone.timedelta(days=1)
        primeira = self.agendar(data_hora=data_hora)
        segunda = self.agendar(data_hora=data_hora, medico=outro_medico)

        self.assertNotEqual(primeira.medico_id, segunda.medico_id)

    def test_cancelar_consulta_salva_motivo_e_status(self):
        consulta = self.agendar()
        cancelada = self.agenda.cancelar_consulta(
            usuario=self.recepcionista,
            consulta=consulta,
            motivo="Paciente não poderá comparecer.",
        )
        cancelada.refresh_from_db()

        self.assertEqual(cancelada.status, StatusConsulta.CANCELADA)
        self.assertIn("Paciente não poderá comparecer", cancelada.observacoes_recepcao)

    def test_cancelar_consulta_realizada_e_rejeitado(self):
        consulta = self.agendar()
        consulta.status = StatusConsulta.REALIZADA
        consulta.save(update_fields=["status"])

        with self.assertRaisesMessage(ValueError, "já realizada"):
            self.agenda.cancelar_consulta(self.recepcionista, consulta)

    def test_cancelar_consulta_sem_permissao_e_negado(self):
        consulta = self.agendar()
        with self.assertRaises(PermissionError):
            self.agenda.cancelar_consulta(self.usuario_base, consulta)

    def test_listar_agenda_exige_permissao_e_filtra_medico(self):
        primeira = self.agendar()
        outro_medico = Medico.objects.create_user(
            username="outro_medico",
            password="password123",
            nome="Dra. Outra",
            cpf="555.555.555-55",
            crm="54321-SP",
        )
        outra = self.agendar(medico=outro_medico)

        consultas = list(self.agenda.listar_agenda_medico(self.medico, self.medico))
        self.assertEqual(consultas, [primeira])
        self.assertNotIn(outra, consultas)

        with self.assertRaises(PermissionError):
            self.agenda.listar_agenda_medico(self.usuario_base, self.medico)

    def test_concluir_atendimento_atualiza_consulta_e_prontuario(self):
        consulta = self.agendar()
        resultado = self.agenda.concluir_atendimento(
            usuario=self.medico,
            consulta=consulta,
            diagnostico="Gripe comum",
            prescricao="Paracetamol 500mg",
        )
        self.prontuario.refresh_from_db()
        resultado.refresh_from_db()

        self.assertEqual(resultado.status, StatusConsulta.REALIZADA)
        self.assertIn("Gripe comum", self.prontuario.historico_diagnosticos)
        self.assertIn("Paracetamol 500mg", self.prontuario.prescricoes)

    def test_concluir_atendimento_sem_permissao_e_negado(self):
        consulta = self.agendar()
        with self.assertRaises(PermissionError):
            self.agenda.concluir_atendimento(
                self.usuario_base, consulta, "Diagnóstico", "Prescrição"
            )

    def test_medico_nao_responsavel_nao_conclui_consulta(self):
        consulta = self.agendar()
        outro_medico = Medico.objects.create_user(
            username="outro_medico",
            password="password123",
            nome="Dra. Outra",
            cpf="555.555.555-55",
            crm="54321-SP",
        )
        with self.assertRaisesMessage(PermissionError, "médico responsável"):
            self.agenda.concluir_atendimento(
                outro_medico, consulta, "Diagnóstico", "Prescrição"
            )

    def test_consulta_concluida_nao_pode_ser_concluida_novamente(self):
        consulta = self.agendar()
        self.agenda.concluir_atendimento(
            self.medico, consulta, "Diagnóstico", "Prescrição"
        )
        with self.assertRaisesMessage(ValueError, "Apenas consultas agendadas"):
            self.agenda.concluir_atendimento(
                self.medico, consulta, "Outro diagnóstico", "Outra prescrição"
            )

    def test_obter_consulta_e_filtrada_pelo_medico_quando_informado(self):
        consulta = self.agendar()
        obtida = self.agenda.obter_consulta(
            usuario=self.medico,
            consulta_id=consulta.pk,
            medico=self.medico,
        )
        self.assertEqual(obtida, consulta)

    def test_resumo_e_detalhamento_exigem_acesso_e_registram_leitura(self):
        consulta = self.agendar()
        resumo = self.agenda.get_resumo_administrativo_consulta(self.medico, consulta)
        detalhes = self.agenda.get_detalhamento_consulta(self.medico, consulta)

        self.assertIn("Carlos Silva", resumo)
        self.assertEqual(detalhes["paciente"]["prontuario"]["historico"], [])
        self.assertEqual(detalhes["medico"]["nome"], "Dr. House")
        self.assertGreaterEqual(self.auditoria.registrar_log.call_count, 2)

        with self.assertRaises(PermissionError):
            self.agenda.get_detalhamento_consulta(self.recepcionista, consulta)
