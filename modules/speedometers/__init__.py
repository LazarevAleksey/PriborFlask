# modules/speedometers/__init__.py
from flask import Blueprint


speedometers_bp = Blueprint(
    "speedometers",
    __name__,
    template_folder="templates",
    static_folder="templates/static",
    static_url_path="/speedometers-static",
)


from . import routes  # <-- ЭТА СТРОКА ОБЯЗАТЕЛЬНА   
    
