import re
from typing import TypedDict


class CategoryConfig(TypedDict):
    name: str
    pages: int

ARTICLE_URL_PATTERN: re.Pattern[str] = re.compile(
    r"https?://argentina\.indymedia\.org/news/\d{4}/\d{2}/\d+\.php",
    re.IGNORECASE
)

MIRROR_ARTICLE_URL_PATTERN: re.Pattern[str] = re.compile(
    r"https?://argentina\.linefeed\.org/news/\d{4}/\d{2}/\d+\.php",
    re.IGNORECASE
)

MAIN_DOMAIN: str = "argentina.indymedia.org"

CATEGORY_CONFIG: dict[int, CategoryConfig] = {
    17: {
        'name': 'Nacionales',
        'pages': 19,
    },
    18: {
        'name': 'Internacionales',
        'pages': 44,
    },
    19: {
        'name': 'Trabajadora/es',
        'pages': 103,
    },
    20: {
        'name': 'Estudiantes',
        'pages': 5,
    },
    21: {
        'name': 'Asambleas',
        'pages': 5,
    },
    22: {
        'name': 'Derechos Humanos',
        'pages': 112,
    },
    23: {
        'name': 'Contra Cultura',
        'pages': 26,
    },
    24: {
        'name': 'English and Translations',
        'pages': 4,
    },
    25: {
        'name': 'Discusiones',
        'pages': 7,
    },
    26: {
        'name': 'Production',
        'pages': 677,
    },
    28: {
        'name': 'Rosario',
        'pages': 69,
    },
    30: {
        'name': 'Pueblos Originarios',
        'pages': 34,
    },
    31: {
        'name': 'Genero',
        'pages': 75,
    },
    34: {
        'name': 'Buenos Aires',
        'pages': 51,
    },
    35: {
        'name': 'Santiago del Estero',
        'pages': 20,
    },
    37: {
        'name': 'Medio Ambiente',
        'pages': 77,
    },
    39: {
        'name': 'La Plata',
        'pages': 104,
    },
    40: {
        'name': 'Educacion',
        'pages': 13,
    },
    41: {
        'name': 'Cordoba',
        'pages': 147,
    },
    43: {
        'name': 'Mar del Plata',
        'pages': 10,
    },
    44: {
        'name': 'Alto Valle',
        'pages': 6,
    },
}

ARCHIVE_URL_TEMPLATE: str = (
    "https://archivo.argentina.indymedia.org/archives/archive_display_by_date.php"
    "?category_id={category_id}&page={page}"
)
