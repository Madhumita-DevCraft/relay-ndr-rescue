from typing import Literal

from pydantic import BaseModel, Field

from .language import pick
from .store import run


class Brand(BaseModel):
    tone: Literal["warm", "brief"] = "warm"
    languages: list[Literal["en", "hi", "hinglish", "ta"]] = Field(
        default=["en", "hi", "hinglish", "ta"], min_length=1
    )
    actions: list[Literal["reattempt", "address_update", "prepaid", "rto"]] = [
        "reattempt",
        "address_update",
        "prepaid",
        "rto",
    ]


def settings(db, t, b):
    data = run(
        db, "SELECT policy FROM brands WHERE tenant=:t AND brand=:b", t=t, b=b
    ).scalar()
    return Brand(**(data or {}))


def style(lang, text, config):
    if config.tone == "brief" or not text:
        return text
    return pick(lang, "Hello! |Namaste! |नमस्ते! |வணக்கம்! ") + text
