#!/usr/bin/env python3
import sqlite3, json, datetime, hashlib

DB='/home/ubuntu/.openclaw/workspace/data/telegram/telegram.db'


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace('+00:00','Z')


def state_hash(chat_id, needs_reply, reason, last_inbound_ts, last_outbound_ts):
    raw=f"{chat_id}|{needs_reply}|{reason}|{last_inbound_ts or ''}|{last_outbound_ts or ''}"
    return hashlib.sha256(raw.encode()).hexdigest()


def run_once(con):
    cur=con.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS followup_events (tg_chat_id INTEGER NOT NULL, emitted_at TEXT NOT NULL, state_hash TEXT NOT NULL, reason TEXT NOT NULL)")

    cur.execute("SELECT tg_chat_id FROM threads")
    threads=[r[0] for r in cur.fetchall()]
    summaries=0
    followups=0
    emitted=0

    for chat_id in threads:
        cur.execute("SELECT ts, from_me, COALESCE(text,'') FROM messages WHERE tg_chat_id=? AND trim(COALESCE(text,''))!='' ORDER BY ts DESC LIMIT 20", (chat_id,))
        rows=cur.fetchall()
        if rows:
            summary=' | '.join([r[2].strip() for r in reversed(rows) if r[2].strip()])[:240] or '(no text)'
            facts=json.dumps({'sampledMessages':len(rows)}, ensure_ascii=False)
            cur.execute("DELETE FROM thread_summaries WHERE tg_chat_id=?", (chat_id,))
            cur.execute("INSERT INTO thread_summaries(platform,tg_chat_id,summary,key_facts_json,updated_at) VALUES('telegram',?,?,?,?)", (chat_id, summary, facts, utc_now()))
            summaries += 1

        cur.execute("SELECT MAX(ts) FROM messages WHERE tg_chat_id=? AND from_me=0", (chat_id,))
        li=cur.fetchone()[0]
        cur.execute("SELECT MAX(ts) FROM messages WHERE tg_chat_id=? AND from_me=1", (chat_id,))
        lo=cur.fetchone()[0]

        needs=1 if (li and (not lo or lo<li)) else 0
        reason='inbound_newer_than_outbound' if needs else 'up_to_date'

        cur.execute("DELETE FROM followups WHERE tg_chat_id=?", (chat_id,))
        cur.execute("INSERT INTO followups(platform,tg_chat_id,last_inbound_ts,last_outbound_ts,needs_reply,reason,updated_at) VALUES('telegram',?,?,?,?,?,?)", (chat_id, li, lo, needs, reason, utc_now()))
        followups += 1

        h=state_hash(chat_id, needs, reason, li, lo)
        cur.execute("SELECT state_hash FROM followup_events WHERE tg_chat_id=? ORDER BY rowid DESC LIMIT 1", (chat_id,))
        prev=cur.fetchone()
        if not prev or prev[0] != h:
            cur.execute("INSERT INTO followup_events(tg_chat_id,emitted_at,state_hash,reason) VALUES(?,?,?,?)", (chat_id, utc_now(), h, reason))
            emitted += 1

    con.commit()
    return {'threads':len(threads),'summaries_upserted':summaries,'followups_upserted':followups,'events_emitted':emitted}


if __name__ == '__main__':
    con=sqlite3.connect(DB)
    out=run_once(con)
    print(json.dumps(out, ensure_ascii=False))
