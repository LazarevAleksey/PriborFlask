# modules/fuses/__init__.py
from flask import Blueprint

fuses_bp = Blueprint(
    "fuses",
    __name__,
    template_folder="templates",
)

from . import routes  # noqa