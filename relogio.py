"""Horário operacional único; o MySQL armazena datas locais sem fuso."""

from datetime import datetime
from zoneinfo import ZoneInfo


def agora():
    return datetime.now(ZoneInfo("America/Sao_Paulo")).replace(tzinfo=None)
