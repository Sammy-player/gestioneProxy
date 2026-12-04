import socket
import subprocess
import time
import sys
import json
import os
from Funzioni import FZ, GestoreListe


HOST = "0.0.0.0"
PORT = 9000

CODE_TEST = "00"
CODE_SQUID_STATUS = "05"
CODE_SQUID_START = "06"
CODE_SQUID_STOP = "07"

# Codici comando per Modalità Squid Moodle (aggiornare se il motore usa codici diversi)
CODE_MOODLE_STATUS = "08"
CODE_MOODLE_START = "09"
CODE_MOODLE_STOP = "10"
# Codici comando per Modalità Squid Moodle (aggiornare se il motore usa codici diversi)
CODE_CISCO_STATUS = "11"
CODE_CISCO_START = "12"
CODE_CISCO_STOP = "13"
# Codici comando per le whitelist
CODE_UPDATE_LIST = "14"

RESPONSE_TEST_OK = "50"
RESPONSE_SQUID_OK = RESPONSE_OK = "OK"
RESPONSE_SQUID_NOK = RESPONSE_NOK = "NOK"
RESPONSE_UNKNOWN_COMMAND = "90"
RESPONSE_ERROR = "99"

SQUID_OPERATION_TIMEOUT = 45
SQUID_CHECK_INTERVAL = 0.5

SQUID_CONF="/etc/squid/squid.conf"
SQUID_CONF_ORI="/opt/gestioneProxy/server/squid.conf"

OBJ_FUNZIONI=FZ("MOODLE",SQUID_CONF,
    "/opt/gestioneProxy/server/moodle/squid_exam",
    SQUID_CONF_ORI
)
OBJ_FUNZIONI_CISCO=FZ("CISCO",SQUID_CONF,
    "/opt/gestioneProxy/server/cisco/squid_exam",
    SQUID_CONF_ORI
)
OBJ_LISTE = GestoreListe(
    {
        "blacklist": "/etc/squid/blacklist.txt",
        "siti_video": "/etc/squid/siti_video.txt",
        "siti_giochi": "/etc/squid/siti_giochi.txt",
        "siti_ai": "/etc/squid/siti_ai.txt",
        "exam_whitelist": "/etc/squid/whitelist/exam_domains.txt",
    },
    OBJ_FUNZIONI,
)

def get_squid_state():
    """
    Restituisce lo stato reale del servizio Squid.

    Possibili esempi:
    active
    inactive
    activating
    deactivating
    failed
    """

    result = subprocess.run(
        [
            "systemctl",
            "is-active",
            "squid",
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )

    squid_state = result.stdout.strip()

    if not squid_state:
        squid_state = "unknown"

    print(
        f"Stato Squid: {squid_state}",
        flush=True,
    )

    return squid_state


def is_squid_active():
    """
    Restituisce True solamente quando
    Squid è realmente active.
    """

    return get_squid_state() == "active"


def wait_for_squid_start(
    timeout=SQUID_OPERATION_TIMEOUT,
):
    """
    Attende che Squid raggiunga realmente
    lo stato active.
    """

    start_time = time.monotonic()

    while (
        time.monotonic() - start_time
        < timeout
    ):
        squid_state = get_squid_state()

        if squid_state == "active":
            return True

        if squid_state == "failed":
            return False

        time.sleep(SQUID_CHECK_INTERVAL)

    return False


def wait_for_squid_stop(
    timeout=SQUID_OPERATION_TIMEOUT,
):
    """
    Attende che Squid abbia realmente
    terminato la fase di arresto.

    Lo stato deactivating NON viene
    considerato come servizio già fermo.
    """

    start_time = time.monotonic()

    while (
        time.monotonic() - start_time
        < timeout
    ):
        squid_state = get_squid_state()

        if squid_state in {
            "inactive",
            "failed",
        }:
            return True

        time.sleep(SQUID_CHECK_INTERVAL)

    return False


def start_squid():
    """
    Richiede a systemd l'avvio di Squid
    e attende che diventi realmente active.
    """

    result = subprocess.run(
        [
            "systemctl",
            "--no-block",
            "start",
            "squid",
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )

    if result.returncode != 0:
        print(
            "Errore durante l'avvio di Squid: "
            f"{result.stderr.strip()}",
            flush=True,
        )

        return False

    return wait_for_squid_start()


def stop_squid():
    """
    Richiede a systemd lo stop di Squid
    e attende la conclusione reale dello shutdown.
    """

    result = subprocess.run(
        [
            "systemctl",
            "--no-block",
            "stop",
            "squid",
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )

    if result.returncode != 0:
        print(
            "Errore durante lo stop di Squid: "
            f"{result.stderr.strip()}",
            flush=True,
        )

        return False

    return wait_for_squid_stop()


def handle_command(code, parameter=None):
    """
    Gestisce i codici ricevuti dal backend.
    """

    if code == CODE_TEST:
        return RESPONSE_TEST_OK

    if code == CODE_SQUID_STATUS:
        if is_squid_active():
            return RESPONSE_SQUID_OK

        return RESPONSE_SQUID_NOK

    if code == CODE_SQUID_START:
        start_completed = start_squid()

        if start_completed:
            return RESPONSE_SQUID_OK

        return RESPONSE_SQUID_NOK

    if code == CODE_SQUID_STOP:
        stop_completed = stop_squid()

        if stop_completed:
            return RESPONSE_SQUID_NOK

        print(
            "Timeout: impossibile confermare "
            "l'arresto completo di Squid",
            flush=True,
        )
    # GESTIONE MOODLE
    if code == CODE_MOODLE_STATUS:
        if OBJ_FUNZIONI.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
    if code == CODE_MOODLE_START:
        OBJ_FUNZIONI.start()
        if OBJ_FUNZIONI.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
    if code == CODE_MOODLE_STOP:
        OBJ_FUNZIONI.stop()
        if OBJ_FUNZIONI.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
    # GESTIONE CISCO
    if code == CODE_CISCO_STATUS:
        if OBJ_FUNZIONI_CISCO.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
    if code == CODE_CISCO_START:
        OBJ_FUNZIONI_CISCO.start()
        if OBJ_FUNZIONI_CISCO.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
    if code == CODE_CISCO_STOP:
        OBJ_FUNZIONI_CISCO.stop()
        if OBJ_FUNZIONI.getStatus():
            return RESPONSE_OK
        return RESPONSE_NOK
        # GESTIONE LISTE
    if code == CODE_UPDATE_LIST:
        if not parameter:
            return RESPONSE_ERROR
        dati = json.loads(parameter)
        if OBJ_LISTE.aggiorna_lista(dati.get("lista", ""), dati.get("domini", [])):
            return RESPONSE_OK
        return RESPONSE_NOK



    #return RESPONSE_ERROR
    print("Codice sconosciuto: ",code)
    return RESPONSE_UNKNOWN_COMMAND


def receive_message(connection):
    """
    Riceve un messaggio terminato da newline.
    """

    data = b""

    while b"\n" not in data:
        chunk = connection.recv(1024)

        if not chunk:
            break

        data += chunk

    return data.decode("utf-8").strip()


def handle_client(connection, address):
    print(
        f"Connessione ricevuta da {address}",
        flush=True,
    )

    try:
        message = receive_message(connection)

        if not message:
            return

        parts = message.split("|", 1)

        code = parts[0].strip()

        parameter = (
            parts[1].strip()
            if len(parts) > 1
            else None
        )

        print(
            f"Codice ricevuto: {code}",
            flush=True,
        )

        print(
            f"Parametro ricevuto: {parameter}",
            flush=True,
        )

        response = handle_command(code, parameter)

    except Exception as error:
        print(
            "Errore durante la gestione "
            f"del comando: {error}",
            flush=True,
        )

        response = RESPONSE_ERROR

    connection.sendall(
        f"{response}\n".encode("utf-8")
    )

    print(
        f"Risposta inviata: {response}",
        flush=True,
    )


def start_server():
    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM,
    ) as server:
        server.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_REUSEADDR,
            1,
        )

        server.bind(
            (
                HOST,
                PORT,
            )
        )

        server.listen()

        print(
            "server-funzionalita-squid avviato "
            f"su {HOST}:{PORT}",
            flush=True,
        )

        while True:
            connection, address = server.accept()

            with connection:
                handle_client(
                    connection,
                    address,
                )

def is_squid_conf():
    with open(SQUID_CONF, "r", encoding="utf-8") as file:
                prima_riga = file.readline()
                return ("MOODLE" in prima_riga) or ("CISCO" in prima_riga)
def inizializzazioneFileDiConfigurazione():
    if not is_squid_conf():
        result = subprocess.run(
                [
                    "cp",
                    SQUID_CONF,
                    SQUID_CONF_ORI,
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
        )
        
        if result.returncode != 0:
            print(
                "Errorissimo nella copia dell'originale "
                f"{result.stderr.strip()}",
                flush=True,
            )        
            return False
    return True
if __name__ == "__main__":
    
    if not inizializzazioneFileDiConfigurazione():
        sys.exit("Errorissimo in fase di inizializzazione")

    start_server()
