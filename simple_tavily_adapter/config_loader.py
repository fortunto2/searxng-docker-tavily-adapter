"""
Configuration loader for Tavily adapter
"""

import os
import yaml
from pathlib import Path
from typing import Dict, Any
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()


class Config:
    def __init__(self, config_path: str | None = None):
        # ADAPTER_CONFIG: a node without Docker (Pearl, runc) keeps the file elsewhere.
        self.config_path = Path(config_path or os.environ.get("ADAPTER_CONFIG", "/srv/searxng-docker/config.yaml"))
        self._config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from unified YAML file"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            # Fallback to default config
            return {
                "adapter": {
                    "searxng_url": "http://searxng:8080",
                    "server": {"host": "0.0.0.0", "port": 8000},
                    "scraper": {
                        "timeout": 10,
                        "max_content_length": 2500,
                        "user_agent": "Mozilla/5.0 (compatible; TavilyBot/1.0)",
                    },
                }
            }

    @property
    def searxng_url(self) -> str:
        # Сначала env, потом конфиг, потом дефолт
        return os.getenv(
            "SEARCH_SERVER",
            self._config.get("adapter", {}).get("searxng_url", "http://searxng:8080"),
        )

    @property
    def server_host(self) -> str:
        return os.getenv(
            "ADAPTER_HOST",
            self._config.get("adapter", {}).get("server", {}).get("host", "0.0.0.0"),
        )

    @property
    def server_port(self) -> int:
        return int(
            os.getenv(
                "ADAPTER_PORT",
                self._config.get("adapter", {}).get("server", {}).get("port", 8000),
            )
        )

    @property
    def scraper_timeout(self) -> int:
        return self._config.get("adapter", {}).get("scraper", {}).get("timeout", 10)

    @property
    def scraper_max_length(self) -> int:
        return (
            self._config.get("adapter", {})
            .get("scraper", {})
            .get("max_content_length", 2500)
        )

    @property
    def scraper_user_agent(self) -> str:
        return (
            self._config.get("adapter", {})
            .get("scraper", {})
            .get("user_agent", "Mozilla/5.0 (compatible; TavilyBot/1.0)")
        )

    @property
    def default_max_results(self) -> int:
        return (
            self._config.get("adapter", {})
            .get("search", {})
            .get("default_max_results", 10)
        )

    @property
    def default_engines(self) -> str:
        return (
            self._config.get("adapter", {})
            .get("search", {})
            # Last-resort default when no config is mounted. duckduckgo was here and is
            # dead for this IP, so the fallback pointed at a dead engine.
            .get("default_engines", "google,brave,bing")
        )


# Глобальный экземпляр конфига
config = Config()
