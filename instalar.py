"""Instala o dados-br no app do Claude para Windows. Chamado pelo instalar.bat.

1. cria um ambiente Python só para o servidor (fora do OneDrive);
2. testa as fontes de dados de verdade;
3. registra o servidor no app do Claude, guardando uma cópia da configuração.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJETO = Path(__file__).resolve().parent
NOME = "dados-br"


def pastas_do_claude() -> list[Path]:
    """O app guarda a configuração em lugares diferentes conforme a forma de instalação."""
    pastas = []
    if os.environ.get("LOCALAPPDATA"):
        pacotes = Path(os.environ["LOCALAPPDATA"]) / "Packages"
        pastas += [p / "LocalCache" / "Roaming" / "Claude" for p in pacotes.glob("*Claude*")]
    if os.environ.get("APPDATA"):
        pastas.append(Path(os.environ["APPDATA"]) / "Claude")
    return [p for p in pastas if p.is_dir()]


def registrar(pasta: Path, python: Path) -> Path:
    """Acrescenta o servidor à configuração sem apagar o que já existe nela."""
    arquivo = pasta / "claude_desktop_config.json"
    config = {}
    if arquivo.exists() and arquivo.read_text(encoding="utf-8-sig").strip():
        try:
            config = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        except ValueError:
            sys.exit(f"\nERRO: este arquivo tem um erro de digitação (vírgula ou chave):\n{arquivo}\n"
                     "Nada foi alterado nele. Corrija o arquivo e rode de novo.")
        shutil.copy2(arquivo, arquivo.with_name(f"claude_desktop_config.backup-{int(time.time())}.json"))
    config.setdefault("mcpServers", {})[NOME] = {"command": str(python), "args": ["-m", "dados_br_mcp.server"]}
    arquivo.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return arquivo


def main() -> None:
    if sys.version_info < (3, 11):
        sys.exit(f"Preciso do Python 3.11 ou mais novo. Este é o {sys.version.split()[0]}.")

    ambiente = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "dados-br-mcp" / "venv"
    python = ambiente / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    print("[1/3] Instalando (pode levar um minuto)...")
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(ambiente)], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "--upgrade", str(PROJETO)], check=True)

    print("[2/3] Testando as fontes de dados...")
    subprocess.run([str(python), str(PROJETO / "testar_ao_vivo.py")], check=False)

    print("[3/3] Registrando no app do Claude...")
    pastas = pastas_do_claude()
    if not pastas:
        sys.exit("Não achei a pasta do app do Claude. Abra o app uma vez e rode de novo.")
    for pasta in pastas:
        print("  Configurado em:", registrar(pasta, python))

    print("\nPronto! Agora feche o Claude de verdade: botão direito no ícone perto do relógio > Sair.")
    print("Abra de novo e confira em Configurações > Desenvolvedor se o dados-br aparece.")


if __name__ == "__main__":
    main()
