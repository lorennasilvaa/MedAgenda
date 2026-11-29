from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render, get_object_or_404
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from .models import AdministradorTI, Medico, Recepcionista, UsuarioClinica
from .services.sistemaServices import SistemaService
from .services.auditoriaServices import AuditoriaService
from .services.agendaServices import AgendaService
from .services.pacienteServices import PacienteService
from .services.prontuarioServices import ProntuarioService


class ClinicaLoginView(LoginView):
    template_name = "base/login.html"
    redirect_authenticated_user = True


def resolver_perfil_usuario(user: UsuarioClinica) -> UsuarioClinica:
    if user.cargo == UsuarioClinica.TipoCargo.RECEPCIONISTA:
        return Recepcionista.objects.get(pk=user.pk)
    if user.cargo == UsuarioClinica.TipoCargo.MEDICO:
        return Medico.objects.get(pk=user.pk)
    if user.cargo == UsuarioClinica.TipoCargo.TI:
        return AdministradorTI.objects.get(pk=user.pk)
    return user

def _obter_sistema_service() -> SistemaService:
    auditoria = AuditoriaService()
    return SistemaService(auditoria_service=auditoria, caminho_log=str(auditoria.caminho_log))


def _obter_agenda_service() -> AgendaService:
    auditoria = AuditoriaService()
    return AgendaService(auditoria_service=auditoria, caminho_log=str(auditoria.caminho_log))


def _obter_paciente_service() -> PacienteService:
    return PacienteService(auditoria_service=AuditoriaService())


def _obter_prontuario_service() -> ProntuarioService:
    return ProntuarioService(auditoria_service=AuditoriaService())

@login_required
def dashboard_view(request):
    ator = resolver_perfil_usuario(request.user)
    if ator.cargo == UsuarioClinica.TipoCargo.RECEPCIONISTA:
        return redirect("painel_recepcionista")
    if ator.cargo == UsuarioClinica.TipoCargo.MEDICO:
        return redirect("painel_medico")
    if ator.cargo == UsuarioClinica.TipoCargo.TI:
        return redirect("painel_admin_ti")
    messages.error(request, "Perfil sem painel configurado.")
    return redirect("login")


@login_required
def painel_recepcionista_view(request):
    ator = resolver_perfil_usuario(request.user)
    agenda_service = _obter_agenda_service()
    paciente_service = _obter_paciente_service()
    if not ator.validar_acesso("consulta:agendar"):
        return render(request, "error/403.html", status=403)

    if request.method == 'POST':
        acao = request.POST.get('acao')
        
        try:
            if acao == 'cadastrar_paciente':
                nome = request.POST.get('nome')
                cpf = request.POST.get('cpf')
                telefone = request.POST.get('telefone')
                
                paciente_service.cadastrar_paciente(
                    usuario=ator, nome=nome, cpf=cpf, telefone=telefone
                )
                messages.success(request, "Paciente cadastrado com sucesso!")

            elif acao == 'agendar_consulta':
                paciente_id = request.POST.get('paciente_id')
                medico_id = request.POST.get('medico_id')
                data_hora = parse_datetime(request.POST.get('data_hora', ''))
                if data_hora is None:
                    raise ValueError("Informe uma data e horário válidos.")
                if timezone.is_naive(data_hora):
                    data_hora = timezone.make_aware(data_hora)
                observacoes = request.POST.get('observacoes_recepcao')
                
                paciente = paciente_service.obter_paciente(ator, paciente_id)
                medico = agenda_service.obter_medico(ator, medico_id)
                
                agenda_service.agendar_consulta(
                    usuario=ator,
                    paciente=paciente,
                    medico=medico,
                    data_hora=data_hora,
                    observacoes_recepcao=observacoes,
                )
                messages.success(request, "Consulta agendada com sucesso!")

            elif acao == 'cancelar_consulta':
                consulta_id = request.POST.get('consulta_id')
                motivo = request.POST.get('motivo')
                
                consulta = agenda_service.obter_consulta(
                    usuario=ator,
                    consulta_id=consulta_id,
                    permissao="consulta:cancelar",
                )
                agenda_service.cancelar_consulta(usuario=ator, consulta=consulta, motivo=motivo)
                messages.success(request, "Consulta cancelada com sucesso!")

        except Exception as e:
            messages.error(request, f"Erro ao realizar a operação: {e}")
            
        return redirect('painel_recepcionista')

    # carregando dados para exibir no template
    consultas = agenda_service.listar_consultas(ator)
    pacientes = paciente_service.listar_pacientes(ator)
    medicos = agenda_service.listar_medicos(ator)

    context = {
        "ator": ator,
        "consultas": consultas,
        "pacientes": pacientes,
        "medicos": medicos,
    }
    return render(request, "usuarios/recepcionista.html", context)


@login_required
def painel_medico_view(request):
    ator = resolver_perfil_usuario(request.user)
    agenda_service = _obter_agenda_service()
    prontuario_service = _obter_prontuario_service()
    if not ator.validar_acesso("consulta:visualizar"):
        return render(request, "error/403.html", status=403)

    if request.method == 'POST':
        acao = request.POST.get('acao')
        
        try:
            if acao == 'finalizar_atendimento':
                consulta_id = request.POST.get('consulta_id')
                diagnostico = request.POST.get('diagnostico')
                prescricao = request.POST.get('prescricao')
                
                # garante que a consulta pertence ao médico logado
                consulta = agenda_service.obter_consulta(
                    usuario=ator, consulta_id=consulta_id, medico=ator
                )
                agenda_service.concluir_atendimento(
                    usuario=ator,
                    consulta=consulta,
                    diagnostico=diagnostico,
                    prescricao=prescricao,
                )
                messages.success(request, "Atendimento finalizado e prontuário atualizado com sucesso!")

            elif acao == 'adicionar_alergia':
                prontuario_id = request.POST.get('prontuario_id')
                alergia = request.POST.get('alergia')
                
                prontuario_service.adicionar_alergia(
                    usuario=ator,
                    prontuario_id=prontuario_id,
                    alergia=alergia,
                )
                messages.success(request, f"Alergia '{alergia}' adicionada com sucesso.")

        except Exception as e:
            messages.error(request, f"Erro ao processar a solicitação: {e}")
            
        return redirect('painel_medico')

    # filtra apenas as consultas destinadas ao médico atual
    consultas = agenda_service.listar_consultas(ator, medico=ator).select_related("paciente__prontuario")

    context = {
        "ator": ator,
        "consultas": consultas,
    }
    return render(request, "usuarios/medico.html", context)

@login_required
def painel_admin_ti_view(request):
    ator = resolver_perfil_usuario(request.user)

    if not (ator.validar_acesso("sistema:gerenciar") or ator.validar_acesso("auditoria:ler")):
        AuditoriaService().registrar_log(
            evento="ACESSO NEGADO ao acessar o painel de administração de TI",
            usuario=ator,
        )
        return render(request, "error/403.html", status=403)

    sistema_service = _obter_sistema_service()
    limite_logs = request.session.get("ti_limite_logs", 100)

    if request.method == "POST":
        acao = request.POST.get("acao", "")

        try:
            if acao == "alterar_cargo":
                usuario_id = request.POST.get("usuario_id")
                novo_cargo = request.POST.get("novo_cargo", "")
                crm = (request.POST.get("crm") or "").strip() or None

                alvo = get_object_or_404(UsuarioClinica, pk=usuario_id)
                sistema_service.alterar_cargo_usuario(
                    ator=ator,
                    alvo=alvo,
                    novo_cargo=novo_cargo,
                    crm=crm,
                )
                messages.success(
                    request,
                    f"Cargo de '{alvo.username}' atualizado para {alvo.get_cargo_display()}.",
                )

            elif acao == "alterar_status":
                usuario_id = request.POST.get("usuario_id")
                ativo = request.POST.get("ativo") == "true"

                alvo = get_object_or_404(UsuarioClinica, pk=usuario_id)
                sistema_service.alterar_status_usuario(
                    ator=ator,
                    alvo=alvo,
                    ativo=ativo,
                )
                estado_texto = "ativada" if ativo else "desativada"
                messages.success(request, f"Conta de '{alvo.username}' {estado_texto}.")

            elif acao == "atualizar_logs":
                limite_raw = request.POST.get("limite", "100")
                limite_informado = int(limite_raw)
                if limite_informado <= 0:
                    raise ValueError("O limite de linhas deve ser maior que zero.")
                request.session["ti_limite_logs"] = limite_informado
                messages.info(request, f"Exibindo até {limite_informado} linhas de auditoria.")
                
            elif acao == "cadastrar_usuario":
                novo_usuario = sistema_service.cadastrar_usuario(
                    ator=ator,
                    username=request.POST.get("username", ""),
                    password=request.POST.get("password", ""),
                    nome=request.POST.get("nome", ""),
                    cpf=request.POST.get("cpf", ""),
                    cargo=request.POST.get("cargo", ""),
                    crm=request.POST.get("crm"),
                )
                messages.success(
                    request,
                    f"Usuário '{novo_usuario.username}' ({novo_usuario.get_cargo_display()}) cadastrado com sucesso!",
                )

            else:
                messages.warning(request, "Ação administrativa não reconhecida.")

        except (PermissionError, ValueError, TypeError) as exc:
            messages.error(request, str(exc))

        return redirect("painel_admin_ti")

    usuarios = []
    if ator.validar_acesso("sistema:gerenciar"):
        try:
            usuarios = sistema_service.listar_usuarios(ator=ator)
        except PermissionError as exc:
            messages.error(request, str(exc))

    logs = []
    if ator.validar_acesso("auditoria:ler"):
        try:
            logs = sistema_service.ler_logs_auditoria(ator=ator, limite=limite_logs)
        except (PermissionError, ValueError) as exc:
            messages.error(request, str(exc))

    contexto = {
        "ator": ator,
        "usuarios": usuarios,
        "cargos_choices": UsuarioClinica.TipoCargo.choices,
        "logs": logs,
        "limite_logs": limite_logs,
    }
    return render(request, "usuarios/admin_ti.html", contexto)
