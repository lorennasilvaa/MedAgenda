from unittest.mock import Mock

from django.test import TestCase

from ..models import Medico, Paciente, Prontuario, Recepcionista, UsuarioClinica
from ..services.pacienteServices import PacienteService
from ..services.prontuarioServices import ProntuarioService


class PacienteServiceTestCase(TestCase):
    def setUp(self):
        self.auditoria = Mock()
        self.service = PacienteService(auditoria_service=self.auditoria)
        self.recepcionista = Recepcionista.objects.create_user(
            username="ana_rec",
            password="password123",
            nome="Ana Recepção",
            cpf="111.111.111-11",
        )
        self.medico = Medico.objects.create_user(
            username="dr_house",
            password="password123",
            nome="Dr. House",
            cpf="222.222.222-22",
            crm="12345-SP",
        )
        self.usuario_base = UsuarioClinica.objects.create_user(
            username="base_user",
            password="password123",
            nome="Usuário Base",
            cpf="333.333.333-33",
        )

    def test_cadastrar_paciente_cria_prontuario_e_registra_log(self):
        paciente = self.service.cadastrar_paciente(
            usuario=self.recepcionista,
            nome="Carlos Silva",
            cpf="444.444.444-44",
            telefone="(84) 99999-0000",
        )

        self.assertTrue(Paciente.objects.filter(pk=paciente.pk).exists())
        self.assertTrue(Prontuario.objects.filter(pk=paciente.prontuario_id).exists())
        self.assertEqual(paciente.prontuario.paciente, paciente)
        self.auditoria.registrar_log.assert_called_once()
        self.assertEqual(
            self.auditoria.registrar_log.call_args.kwargs["usuario"], self.recepcionista
        )

    def test_nao_cadastra_dois_pacientes_com_o_mesmo_cpf(self):
        self.service.cadastrar_paciente(
            self.recepcionista, "Carlos Silva", "444.444.444-44"
        )
        with self.assertRaisesMessage(ValueError, "CPF"):
            self.service.cadastrar_paciente(
                self.recepcionista, "Outro Nome", "444.444.444-44"
            )
        self.assertEqual(Paciente.objects.filter(cpf="444.444.444-44").count(), 1)

    def test_cadastrar_paciente_sem_permissao_e_negado_e_auditado(self):
        with self.assertRaises(PermissionError):
            self.service.cadastrar_paciente(
                self.medico, "Carlos Silva", "444.444.444-44"
            )
        self.auditoria.registrar_log.assert_called_once()
        self.assertFalse(Paciente.objects.exists())

    def test_listar_e_obter_paciente_exigem_permissao_de_agendamento(self):
        paciente = self.service.cadastrar_paciente(
            self.recepcionista, "Carlos Silva", "444.444.444-44"
        )

        self.assertEqual(list(self.service.listar_pacientes(self.recepcionista)), [paciente])
        self.assertEqual(
            self.service.obter_paciente(self.recepcionista, paciente.pk), paciente
        )
        with self.assertRaises(PermissionError):
            self.service.listar_pacientes(self.usuario_base)
        with self.assertRaises(PermissionError):
            self.service.obter_paciente(self.usuario_base, paciente.pk)


class ProntuarioServiceTestCase(TestCase):
    def setUp(self):
        self.auditoria = Mock()
        self.service = ProntuarioService(auditoria_service=self.auditoria)
        self.medico = Medico.objects.create_user(
            username="dr_house",
            password="password123",
            nome="Dr. House",
            cpf="111.111.111-11",
            crm="12345-SP",
        )
        self.recepcionista = Recepcionista.objects.create_user(
            username="ana_rec",
            password="password123",
            nome="Ana Recepção",
            cpf="222.222.222-22",
        )
        self.prontuario = Prontuario.objects.create()
        self.paciente = Paciente.objects.create(
            nome="Carlos Silva",
            cpf="333.333.333-33",
            prontuario=self.prontuario,
        )

    def test_adicionar_alergia_salva_e_registra_log(self):
        self.service.adicionar_alergia(
            usuario=self.medico,
            prontuario_id=self.prontuario.pk,
            alergia="Dipirona",
        )
        self.prontuario.refresh_from_db()

        self.assertIn("Dipirona", self.prontuario.alergias)
        self.auditoria.registrar_log.assert_called_once()
        self.assertEqual(self.auditoria.registrar_log.call_args.kwargs["usuario"], self.medico)

    def test_alergia_vazia_ou_repetida_nao_altera_prontuario(self):
        self.service.adicionar_alergia(self.medico, self.prontuario.pk, "Dipirona")
        self.auditoria.reset_mock()

        self.service.adicionar_alergia(self.medico, self.prontuario.pk, "Dipirona")
        self.service.adicionar_alergia(self.medico, self.prontuario.pk, "   ")
        self.prontuario.refresh_from_db()

        self.assertEqual(self.prontuario.alergias, ["Dipirona"])
        self.auditoria.registrar_log.assert_not_called()

    def test_adicionar_alergia_sem_permissao_nao_altera_prontuario(self):
        with self.assertRaises(PermissionError):
            self.service.adicionar_alergia(
                self.recepcionista, self.prontuario.pk, "Dipirona"
            )

        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.alergias, [])
        self.auditoria.registrar_log.assert_called_once()

    def test_registrar_atendimento_salva_diagnostico_e_prescricao(self):
        resultado = self.service.registrar_atendimento(
            usuario=self.medico,
            prontuario=self.prontuario,
            diagnostico="Gripe comum",
            prescricao="Paracetamol 500mg",
        )
        self.prontuario.refresh_from_db()

        self.assertEqual(resultado, self.prontuario)
        self.assertIn("Gripe comum", self.prontuario.historico_diagnosticos)
        self.assertIn("Paracetamol 500mg", self.prontuario.prescricoes)

    def test_registrar_atendimento_sem_permissao_nao_salva_dados(self):
        with self.assertRaises(PermissionError):
            self.service.registrar_atendimento(
                self.recepcionista,
                self.prontuario,
                "Diagnóstico indevido",
                "Prescrição indevida",
            )

        self.prontuario.refresh_from_db()
        self.assertEqual(self.prontuario.historico_diagnosticos, [])
        self.assertEqual(self.prontuario.prescricoes, [])
        self.auditoria.registrar_log.assert_called_once()
