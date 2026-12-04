import json
import re
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from clientMotore import MotoreNonAttivoError, send_command
from database import get_database
from models import ListaDominio, Proxy

router = APIRouter(
    prefix="/api/liste",
    tags=["Gestione liste Squid"],
)

CODE_UPDATE_LIST = "14"

LISTE_DISPONIBILI = {
    "blacklist": {
        "titolo": "Blacklist (Blocco totale)",
        "file": "/etc/squid/blacklist.txt",
        "dettaglio": "Sbarramento totale: questi siti non si aprono proprio (appare subito una pagina di blocco). [Tecnico: HTTP 403 Access Denied]",
    },
    "siti_video": {
        "titolo": "Pool 1 - Siti Video e Streaming",
        "file": "/etc/squid/siti_video.txt",
        "dettaglio": "Effetto 'lumaca' per video e social: la pagina si apre, ma i video girano a vuoto e non partono (il PC del prof invece naviga normale). [Tecnico: Burst 130 KB, poi 7,5 KB/s]",
    },
    "siti_giochi": {
        "titolo": "Pool 2 - Siti Giochi",
        "file": "/etc/squid/siti_giochi.txt",
        "dettaglio": "Freno a mano per i giochi: la schermata iniziale si carica, ma appena parte il gioco diventa talmente lento da essere ingiocabile (il PC del prof non ha limiti). [Tecnico: Burst 1,5 MB, poi 18 KB/s]",
    },
    "siti_ai": {
        "titolo": "Pool 3 - Intelligenza Artificiale",
        "file": "/etc/squid/siti_ai.txt",
        "dettaglio": "Blocco ultra-stretto (ottimo per chat A.I. e siti ostici): la connessione viene strozzata subito finché il sito non va in errore di caricamento (PC del prof escluso). [Tecnico: Burst 40 KB, poi 2,5 KB/s]",
    },
    "exam_whitelist": {
        "titolo": "Whitelist Esame (Moodle / Cisco)",
        "file": "/etc/squid/whitelist/exam_domains.txt",
        "dettaglio": "Lista 'isola felice' per le verifiche: quando attivi la modalità Esame, i ragazzi possono aprire SOLO i siti scritti qui dentro e tutto il resto di Internet è spento.",
    },
}




class DominioCreate(BaseModel):
    dominio: str


class SyncRequest(BaseModel):
    proxy_id: int | None = None  # Se None, sincronizza su TUTTI i proxy


class ImportaDominiRequest(BaseModel):
    testo: str


def normalizza_dominio(raw: str) -> str:
    val = raw.strip().lower()
    if not val or val.startswith("#"):
        return ""
    for prefisso in ("https://", "http://"):
        if val.startswith(prefisso):
            val = val[len(prefisso):]
    return val.split("/")[0].strip()



@router.get("")
def get_tutte_le_liste(database: Session = Depends(get_database)):
    risultato = []
    for codice, info in LISTE_DISPONIBILI.items():
        righe = database.scalars(
            select(ListaDominio)
            .where(ListaDominio.codice_lista == codice)
            .order_by(ListaDominio.dominio)
        ).all()

        risultato.append({
            "codice": codice,
            "descrizione": info["titolo"],
            "file": info["file"],
            "dettaglio": info["dettaglio"],
            "domini": [{"id": r.id, "dominio": r.dominio} for r in righe],
        })


    return risultato


@router.post("/{codice_lista}/domini", status_code=status.HTTP_201_CREATED)
def aggiungi_dominio(
    codice_lista: str,
    request: DominioCreate,
    database: Session = Depends(get_database),
):
    if codice_lista not in LISTE_DISPONIBILI:
        raise HTTPException(status_code=404, detail="Lista non trovata")

    dominio_pulito = normalizza_dominio(request.dominio)
    if len(dominio_pulito) < 3:
        raise HTTPException(status_code=400, detail="Dominio non valido")

    esistente = database.scalar(
        select(ListaDominio).where(
            ListaDominio.codice_lista == codice_lista,
            ListaDominio.dominio == dominio_pulito,
        )
    )
    if esistente:
        raise HTTPException(status_code=409, detail="Dominio già presente nella lista")

    nuovo = ListaDominio(codice_lista=codice_lista, dominio=dominio_pulito)
    database.add(nuovo)
    database.commit()
    database.refresh(nuovo)

    return {"id": nuovo.id, "dominio": nuovo.dominio}

@router.post("/{codice_lista}/importa")
def importa_domini(
    codice_lista: str,
    request: ImportaDominiRequest,
    database: Session = Depends(get_database),
):
    if codice_lista not in LISTE_DISPONIBILI:
        raise HTTPException(status_code=404, detail="Lista non trovata")

    esistenti = set(
        database.scalars(
            select(ListaDominio.dominio).where(
                ListaDominio.codice_lista == codice_lista
            )
        ).all()
    )

    aggiunti = 0
    for riga in request.testo.splitlines():
        riga_pulita = riga.strip()
        if not riga_pulita or riga_pulita.startswith("#"):
            continue
        for token in re.split(r"[,;\s]+", riga_pulita):
            dom = normalizza_dominio(token)
            if len(dom) >= 3 and dom not in esistenti:
                database.add(ListaDominio(codice_lista=codice_lista, dominio=dom))
                esistenti.add(dom)
                aggiunti += 1

    database.commit()
    return {"success": True, "aggiunti": aggiunti}

@router.delete("/{codice_lista}/domini/{dominio_id}")
def rimuovi_dominio(
    codice_lista: str,
    dominio_id: int,
    database: Session = Depends(get_database),
):
    record = database.get(ListaDominio, dominio_id)
    if not record or record.codice_lista != codice_lista:
        raise HTTPException(status_code=404, detail="Dominio non trovato")

    database.delete(record)
    database.commit()
    return {"success": True, "message": "Dominio rimosso"}


@router.post("/{codice_lista}/sync")
def sincronizza_lista(
    codice_lista: str,
    request: SyncRequest,
    database: Session = Depends(get_database),
):
    if codice_lista not in LISTE_DISPONIBILI:
        raise HTTPException(status_code=404, detail="Lista non trovata")

    domini = database.scalars(
        select(ListaDominio.dominio).where(
            ListaDominio.codice_lista == codice_lista
        )
    ).all()

    if request.proxy_id is not None:
        proxy = database.get(Proxy, request.proxy_id)
        if not proxy:
            raise HTTPException(status_code=404, detail="Proxy non trovato")
        proxies_target = [proxy]
    else:
        proxies_target = database.scalars(select(Proxy)).all()

    if not proxies_target:
        raise HTTPException(status_code=400, detail="Nessun proxy registrato nel sistema")

    payload = json.dumps({
        "lista": codice_lista,
        "domini": list(domini),
    })

    report = []
    for p in proxies_target:
        try:
            risposta = send_command(
                host=p.indirizzoIP,
                code=CODE_UPDATE_LIST,
                parameter=payload,
                timeout=10.0,
            )
            report.append({
                "codiceProxy": p.codiceProxy,
                "descrizione": p.descrizione,
                "ip": p.indirizzoIP,
                "success": risposta == "OK",
                "dettaglio": "Sincronizzato" if risposta == "OK" else f"Risposta: {risposta}",
            })
        except MotoreNonAttivoError:
            report.append({
                "codiceProxy": p.codiceProxy,
                "descrizione": p.descrizione,
                "ip": p.indirizzoIP,
                "success": False,
                "dettaglio": "Motore non raggiungibile",
            })

    return {"success": True, "report": report}
