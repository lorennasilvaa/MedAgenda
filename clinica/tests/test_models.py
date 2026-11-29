from django.test import TestCase
from django.utils import timezone

from ..interfaces import IValidadorAcesso
from ..models import (
    AdministradorTI,
    Consulta,
    Medico,
    Paciente,
    Prontuario,
    Recepcionista,
    StatusConsulta,
    UsuarioClinica,
)


class ModelosClinicaTestCase(TestCase):
    def setUp(self):
        self.medico = Medico.objects.create_user(
            username="drhouse",
            password="password123",
            nome="Dr. House",
            cpf="111.111.111-11",
            crm="12345-SP",
        )
        self.prontuario = Prontuario.objects.create()
        self.paciente = Paciente.objects.create(
            nome="Carlos Silva",
            cpf="333.333.333-33",
            telefone="(11) 98888-7777",
            prontuario=self.prontuario,
        )

    def test_paciente_e_prontuario_persistem_com_relacao_um_para_um(self):
        paciente = Paciente.objects.select_related("prontuario").get(pk=self.paciente.pk)
        prontuario = Prontuario.objects.get(pk=self.prontuario.pk)

        self.assertEqual(paciente.prontuario, prontuario)
        self.assertEqual(prontuario.paciente, paciente)
        self.assertEqual(paciente.nome, "Carlos Silva")
        self.assertEqual(paciente.cpf, "333.333.333-33")

    def test_consulta_persiste_relacoes_dados_e_status_padrao(self):
        data_hora = timezone.now()
        consulta = Consulta.objects.create(
            paciente=self.paciente,
            medico=self.medico,
            data_hora=data_hora,
            observacoes_recepcao="Paciente com febre leve.",
        )

        consulta = Consulta.objects.select_related("paciente", "medico").get(pk=consulta.pk)
        self.assertEqual(consulta.paciente, self.paciente)
        self.assertEqual(consulta.medico, self.medico)
        self.assertEqual(consulta.data_hora, data_hora)
        self.assertEqual(consulta.status, StatusConsulta.AGENDADA)
        self.assertEqual(consulta.observacoes_recepcao, "Paciente com febre leve.")

    def test_textos_dos_models(self):
        consulta = Consulta.objects.create(
            paciente=self.paciente,
            medico=self.medico,
            data_hora=timezone.now(),
        )
        self.assertIn("Carlos Silva", str(self.paciente))
        self.assertIn(str(self.prontuario.pk), str(self.prontuario))
        self.assertIn("Carlos Silva", str(consulta))


class PermissoesDosPerfisTestCase(TestCase):
    def setUp(self):
        self.recepcionista = Recepcionista.objects.create_user(
            username="ana_rec",
            password="123",
            nome="Ana Paula",
            cpf="111.111.111-11",
        )
        self.medico = Medico.objects.create_user(
            username="dr_silva",
            password="123",
            nome="Dr. Carlos Silva",
            cpf="222.222.222-22",
            crm="CRM-RN 1234",
        )
        self.admin_ti = AdministradorTI.objects.create_user(
            username="joao_ti",
            password="123",
            nome="João Souza",
            cpf="333.333.333-33",
        )

    def test_interface_de_acesso_e_implementada_pelos_perfis(self):
        for perfil in (UsuarioClinica, Recepcionista, Medico, AdministradorTI):
            self.assertTrue(issubclass(perfil, IValidadorAcesso))
        self.assertIsInstance(self.medico, IValidadorAcesso)

    def test_permissoes_de_recepcionista(self):
        self.assertTrue(self.recepcionista.validar_acesso("consulta:agendar"))
        self.assertTrue(self.recepcionista.validar_acesso("consulta:cancelar"))
        self.assertTrue(self.recepcionista.validar_acesso("paciente:cadastrar"))
        self.assertFalse(self.recepcionista.validar_acesso("prontuario:ler"))
        self.assertFalse(self.recepcionista.validar_acesso("prontuario:escrever"))

    def test_permissoes_de_medico(self):
        self.assertTrue(self.medico.validar_acesso("prontuario:ler"))
        self.assertTrue(self.medico.validar_acesso("prontuario:escrever"))
        self.assertTrue(self.medico.validar_acesso("consulta:visualizar"))
        self.assertTrue(self.medico.validar_acesso("consulta:concluir"))
        self.assertFalse(self.medico.validar_acesso("consulta:agendar"))
        self.assertEqual(self.medico.crm, "CRM-RN 1234")

    def test_permissoes_de_administrador_ti(self):
        self.assertTrue(self.admin_ti.validar_acesso("sistema:gerenciar"))
        self.assertTrue(self.admin_ti.validar_acesso("auditoria:ler"))
        self.assertFalse(self.admin_ti.validar_acesso("prontuario:ler"))

    def test_usuario_base_nao_recebe_permissoes_de_perfil(self):
        usuario = UsuarioClinica.objects.create_user(
            username="base_user",
            password="123",
            nome="Usuário Base",
            cpf="444.444.444-44",
        )
        self.assertEqual(usuario.obter_permissoes(), set())
