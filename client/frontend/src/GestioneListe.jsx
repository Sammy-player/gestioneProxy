import { useEffect, useState } from 'react'
import './GestioneAttributiProxy.css'
import './GestioneListe.css'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8100'

export default function GestioneListe({ onBack, onLogout }) {
    const [liste, setListe] = useState([])
    const [proxies, setProxies] = useState([])
    const [codice, setCodice] = useState('blacklist')
    const [dominio, setDominio] = useState('')
    const [testoMassivo, setTestoMassivo] = useState('')
    const [mostraImport, setMostraImport] = useState(false)
    const [targetProxy, setTargetProxy] = useState('all')
    const [msg, setMsg] = useState('')
    const [report, setReport] = useState([])

    async function carica() {
        const [r1, r2] = await Promise.all([
            fetch(`${API_URL}/api/liste`),
            fetch(`${API_URL}/api/proxy`),
        ])
        if (r1.ok) setListe(await r1.json())
        if (r2.ok) setProxies(await r2.json())
    }

    useEffect(() => { carica() }, [])

    const attiva = liste.find((l) => l.codice === codice)

    async function aggiungi(e) {
        e.preventDefault()
        if (!dominio.trim()) return
        const res = await fetch(`${API_URL}/api/liste/${codice}/domini`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ dominio }),
        })
        if (res.ok) { setDominio(''); setMsg('Sito aggiunto'); carica() }
    }

    async function importa(e) {
        e.preventDefault()
        if (!testoMassivo.trim()) return
        const res = await fetch(`${API_URL}/api/liste/${codice}/importa`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ testo: testoMassivo }),
        })
        if (res.ok) {
            const d = await res.json()
            setTestoMassivo('')
            setMostraImport(false)
            setMsg(`Importati ${d.aggiunti} nuovi domini`)
            carica()
        }
    }

    async function rimuovi(id) {
        const res = await fetch(`${API_URL}/api/liste/${codice}/domini/${id}`, { method: 'DELETE' })
        if (res.ok) { setMsg('Sito cancellato'); carica() }
    }

    async function sincronizza() {
        setMsg('Sincronizzazione in corso...')
        const res = await fetch(`${API_URL}/api/liste/${codice}/sync`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ proxy_id: targetProxy === 'all' ? null : Number(targetProxy) }),
        })
        const data = await res.json()
        setReport(data.report || [])
        setMsg('Sincronizzazione completata')
    }

    return (
        <main className="proxy-page">
            <header className="proxy-header">
                <h1>Liste e Whitelist Squid</h1>
                <div className="proxy-header-actions">
                    <button className="proxy-button secondary compact" onClick={onBack}>← Proxy</button>
                    <button className="proxy-button secondary compact" onClick={onLogout}>Esci</button>
                </div>
            </header>

            {msg && <p className="proxy-message success">{msg}</p>}

            <div className="liste-layout">
                <aside className="liste-sidebar">
                    {liste.map((l) => (
                        <button key={l.codice} className={`liste-tab-button ${l.codice === codice ? 'active' : ''}`}
                            onClick={() => { setCodice(l.codice); setReport([]); setMsg('') }}>
                            <span>{l.descrizione}</span>
                            <span className="liste-badge">{l.domini.length}</span>
                        </button>
                    ))}
                </aside>

                {attiva && (
                    <div className="proxy-card liste-editor-card">
                        <div className="liste-info-banner">
                            <h3>{attiva.descrizione} — <code>{attiva.file}</code></h3>
                            <p>{attiva.dettaglio}</p>
                        </div>


                        <p className="liste-help-text">
                            Scrivi il nome del sito da inserire: metti un <strong>puntino davanti</strong> (es. <code>.poki.com</code>) se vuoi prendere tutto il sito e le sue sotto-pagine, oppure scrivilo <strong>senza puntino</strong> (es. <code>https://google.com</code>) per colpire solo quell'indirizzo preciso senza toccare il resto (come Google Drive o Classroom).
                        </p>


                        <form className="liste-add-form" onSubmit={aggiungi}>
                            <input value={dominio} onChange={(e) => setDominio(e.target.value)}
                                placeholder="es. .poki.com oppure https://google.com" />
                            <button className="proxy-button primary" type="submit" disabled={!dominio.trim()}>
                                + Aggiungi
                            </button>
                            <button className="proxy-button secondary" type="button"
                                onClick={() => setMostraImport(!mostraImport)}>
                                {mostraImport ? 'Chiudi import' : '📋 Incolla da elenco'}
                            </button>
                        </form>

                        {mostraImport && (
                            <form className="liste-import-box" onSubmit={importa}>
                                <textarea rows={5} value={testoMassivo}
                                    onChange={(e) => setTestoMassivo(e.target.value)}
                                    placeholder="Digita o incolla i domini separati da a capo, virgola, punto e virgola o spazio..." />
                                <button className="proxy-button primary" type="submit" disabled={!testoMassivo.trim()}>
                                    Importa tutti
                                </button>
                            </form>
                        )}

                        <ul className="liste-domini-grid">
                            {attiva.domini.map((d) => (
                                <li key={d.id} className="liste-dominio-chip">
                                    <span>{d.dominio}</span>
                                    <button type="button" onClick={() => rimuovi(d.id)}>×</button>
                                </li>
                            ))}
                        </ul>

                        <div className="liste-sync-bar">
                            <select value={targetProxy} onChange={(e) => setTargetProxy(e.target.value)}>
                                <option value="all">Tutti i laboratori ({proxies.length})</option>
                                {proxies.map((p) => (
                                    <option key={p.id} value={p.id}>{p.codiceProxy} — {p.descrizione} ({p.indirizzoIP})</option>
                                ))}
                            </select>
                            <button className="proxy-button primary" onClick={sincronizza}>
                                ↻ Sincronizza lista e ricarica Squid
                            </button>
                        </div>

                        {report.length > 0 && (
                            <ul className="liste-report-box">
                                {report.map((r) => (
                                    <li key={r.codiceProxy} className={r.success ? 'ok' : 'ko'}>
                                        {r.success ? '✅' : '❌'} {r.codiceProxy} ({r.ip}): {r.dettaglio}
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                )}
            </div>
        </main>
    )
}
