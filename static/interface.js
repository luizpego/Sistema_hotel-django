// Melhorias progressivas: salvar, confirmar e validar continuam no servidor.
const letras = document.getElementById('letras');
function aplicarLetras(grandes) {
    document.documentElement.classList.toggle('letras-grandes', grandes);
    if (letras) {
        letras.textContent = grandes ? 'Restaurar letras' : 'Aumentar letras';
        letras.setAttribute('aria-pressed', String(grandes));
    }
}
try { aplicarLetras(localStorage.getItem('hotel-letras') === 'grandes'); } catch { /* Preferência opcional. */ }
if (letras) letras.addEventListener('click', () => {
    const grandes = !document.documentElement.classList.contains('letras-grandes');
    aplicarLetras(grandes);
    try { localStorage.setItem('hotel-letras', grandes ? 'grandes' : 'padrao'); } catch { /* Funciona sem armazenamento. */ }
});
for (const botao of document.querySelectorAll('.close-message')) {
    botao.addEventListener('click', () => {
        botao.closest('.message').remove();
        document.getElementById('conteudo').focus();
    });
}
document.querySelector('.message.error')?.focus();
const mostrarSenha = document.getElementById('mostrar-senha');
if (mostrarSenha) mostrarSenha.addEventListener('click', () => {
    const campo = document.getElementById('senha');
    const mostrar = campo.type === 'password';
    campo.type = mostrar ? 'text' : 'password';
    mostrarSenha.textContent = mostrar ? 'Ocultar senha' : 'Mostrar senha';
    mostrarSenha.setAttribute('aria-pressed', String(mostrar));
});
const avisoSessao = document.getElementById('aviso-sessao');
if (avisoSessao) {
    setTimeout(() => { avisoSessao.hidden = false; }, (Number(avisoSessao.dataset.limite) - 120) * 1000);
}
// Evita cliques acidentais; a idempotência no banco protege também sem JS.
for (const form of document.querySelectorAll('form[method="post"]')) {
    form.addEventListener('submit', () => {
        for (const botao of form.querySelectorAll('button[type="submit"],button:not([type])')) {
            botao.disabled = true;
            botao.dataset.enviando = 'sim';
        }
    });
}
window.addEventListener('pageshow', () => {
    for (const botao of document.querySelectorAll('[data-enviando]')) botao.disabled = false;
});

const tipoRelatorio = document.getElementById('relatorio-tipo');

function atualizarCamposRelatorio() {
    const personalizado = tipoRelatorio.value === 'personalizado';
    const mensal = tipoRelatorio.value === 'mes';
    document.getElementById('campo-mes').hidden = !mensal;
    document.getElementById('campo-ano').hidden = personalizado;
    document.getElementById('campo-inicio').hidden = !personalizado;
    document.getElementById('campo-fim').hidden = !personalizado;
    for (const nome of ['mes', 'ano', 'inicio', 'fim']) {
        const campo = document.getElementById('relatorio-' + nome);
        campo.disabled = campo.closest('.field').hidden;
        campo.required = !campo.disabled;
    }
}

if (tipoRelatorio) {
    tipoRelatorio.addEventListener('change', atualizarCamposRelatorio);
    atualizarCamposRelatorio();
    document.getElementById('imprimir-relatorio').addEventListener('click', () => window.print());
}
