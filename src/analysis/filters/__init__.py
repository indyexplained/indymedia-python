from .whitelist_AT import WORD_WHITELIST_AT
from .whitelist_x import WORD_WHITELIST_X
from .whitelist_e import WORD_WHITELIST_E
from .whitelist_i import WORD_WHITELIST_I

WORD_WHITELIST: dict[str, set[str]] = {
    "AT": WORD_WHITELIST_AT,
    "X": WORD_WHITELIST_X,
    "E" : WORD_WHITELIST_E,
    "I" : WORD_WHITELIST_I
}