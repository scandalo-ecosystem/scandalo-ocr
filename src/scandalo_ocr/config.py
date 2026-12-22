"""Configuración del servicio, por variables de entorno."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    # Los secretos no aparecen al imprimir la configuración.
    db_url: str
    """postgresql://servidor:puerto/base, sin usuario ni contraseña."""
    db_usuario: str
    db_contrasena: str = field(repr=False)
    supabase_url: str
    supabase_clave: str = field(repr=False)
    ia_simulada: bool
    ia_url: str
    ia_modelo: str
    ia_clave: str = field(repr=False)

    @staticmethod
    def leer(entorno: Mapping[str, str] = os.environ) -> "Config":
        def valor(nombre: str, defecto: str = "") -> str:
            return entorno.get(nombre, "").strip() or defecto

        return Config(
            db_url=valor("DB_URL"),
            db_usuario=valor("DB_USUARIO"),
            db_contrasena=valor("DB_CONTRASENA"),
            supabase_url=valor("SUPABASE_URL").rstrip("/"),
            supabase_clave=valor("SUPABASE_CLAVE_SECRETA"),
            ia_simulada=valor("ASISTENTE_IA").lower() == "simulado",
            ia_url=valor("DEEPSEEK_URL", "https://api.deepseek.com").rstrip("/"),
            ia_modelo=valor("DEEPSEEK_MODELO", "deepseek-flash"),
            ia_clave=valor("DEEPSEEK_API_KEY"),
        )

    def faltan(self) -> list[str]:
        """Variables sin las que no se pueden leer comprobantes."""
        necesarias = {
            "DB_URL": self.db_url,
            "DB_USUARIO": self.db_usuario,
            "DB_CONTRASENA": self.db_contrasena,
            "SUPABASE_URL": self.supabase_url,
            "SUPABASE_CLAVE_SECRETA": self.supabase_clave,
            "DEEPSEEK_API_KEY": self.ia_clave or self.ia_simulada,
        }
        return [nombre for nombre, valor in necesarias.items() if not valor]
