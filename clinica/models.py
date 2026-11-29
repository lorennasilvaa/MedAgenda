from django.db import models
from django.contrib.auth.models import AbstractUser
from .interfaces import IValidadorAcesso

import uuid

class UsuarioClinica(AbstractUser):
    class TipoCargo(models.TextChoices):
        RECEPCIONISTA = 'REC', 'Recepcionista'
        MEDICO = 'MED', 'Médico'
        TI = 'TI', 'Administrador de TI'

    nome = models.CharField(max_length=50)
    cpf = models.CharField(max_length=14, unique=True)
    cargo = models.CharField(max_length=3, choices=TipoCargo.choices, default=TipoCargo.RECEPCIONISTA)
    
    # Campo específico de médico, mas mantido opcional na base para suportar o Proxy Model
    crm = models.CharField(max_length=15, unique=True, null=True, blank=True)

    def validar_acesso(self, permissao: str) -> bool:
        return permissao in self.obter_permissoes()

    def obter_permissoes(self) -> set:
        return set()
    

# Registra formalmente que a classe do Django implementa a Interface
IValidadorAcesso.register(UsuarioClinica)

class Recepcionista(UsuarioClinica):
    class Meta:
        proxy = True

    def obter_permissoes(self) -> set:
        return {"consulta:agendar", "consulta:cancelar", "paciente:cadastrar"}


class Medico(UsuarioClinica):
    class Meta:
        proxy = True

    def obter_permissoes(self) -> set:
        return {
            "prontuario:ler", "prontuario:escrever", "consulta:visualizar",
            "consulta:concluir",
        }


class AdministradorTI(UsuarioClinica):
    class Meta:
        proxy = True

    def obter_permissoes(self) -> set:
        return {"sistema:gerenciar", "auditoria:ler"}


class Prontuario(models.Model):
    # o campo ID utiliza UUID ao invés de números sequenciais para garantir que os IDs dos registros não possuam conexão entre eles
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # atributos do tipo list<string> mapeados com JSONField
    historico_diagnosticos = models.JSONField(default=list, blank=True)
    prescricoes = models.JSONField(default=list, blank=True)
    alergias = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"Prontuário: {self.id}"

class Paciente(models.Model):
    nome = models.CharField(max_length=255)
    cpf = models.CharField(max_length=14, unique=True)
    telefone = models.CharField(max_length=20, blank=True, null=True)

    # Relação de composição com o Prontuário (1 para 1)
    # on_delete=models.CASCADE garante que se o paciente for apagado, o prontuário vinculado também será.
    prontuario = models.OneToOneField(
        'Prontuario', 
        on_delete=models.CASCADE, 
        related_name='paciente'
    )

    def __str__(self):
        return f"{self.nome} (CPF: {self.cpf})"

class StatusConsulta(models.TextChoices):
    AGENDADA = 'AGENDADA', 'Agendada'
    REALIZADA = 'REALIZADA', 'Realizada'
    CANCELADA = 'CANCELADA', 'Cancelada'

class Consulta(models.Model):
    paciente = models.ForeignKey('Paciente', on_delete=models.CASCADE, related_name='consultas')
    medico = models.ForeignKey('Medico', on_delete=models.PROTECT, related_name='consultas')
    data_hora = models.DateTimeField()
    observacoes_recepcao = models.TextField(blank=True, null=True)

    status = models.CharField(
        max_length=20,
        choices=StatusConsulta.choices,
        default=StatusConsulta.AGENDADA
    )

    def __str__(self):
        return f"Consulta de {self.paciente.nome} com Dr(a). {self.medico.nome} em {self.data_hora}"
