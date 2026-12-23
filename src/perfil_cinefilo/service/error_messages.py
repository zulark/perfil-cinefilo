from perfil_cinefilo.domain.errors import InputError
from perfil_cinefilo.texts.messages import Messages


def error_text(error: InputError, messages: Messages) -> str:
    # Quando o erro traz números ("só 12 filmes"), a versão detalhada diz mais que a genérica
    detailed = f"errors.detailed.{error.code.value}"
    if error.details and detailed in messages.entries:
        return messages.render(detailed, **error.details)
    return messages.render_error(error)
