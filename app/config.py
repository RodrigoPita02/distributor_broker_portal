from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_title: str = "Distributor & Broker Search"
    excel_path: str = "data/Distributor_Broker_to_buy.xlsx"
    sheet_name: str = "Distributor_Broker to buy"
    cache_seconds: int = 300
    max_export_rows: int = 20000
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def resolved_excel_path(self) -> Path:
        p = Path(self.excel_path)
        return p if p.is_absolute() else Path(__file__).resolve().parents[1] / p

settings = Settings()
