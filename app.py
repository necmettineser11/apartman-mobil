import os
from flask import Flask, render_template, request, session, redirect, url_for
import psycopg2
from psycopg2.extras import RealDictCursor

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "apartman_pro_gizli_anahtar_2026")

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "aws-0-ap-northeast-1" ".pooler." "supabase.com"),
    "port": os.environ.get("DB_PORT", "5432"),
    "database": os.environ.get("DB_NAME", "postgres"),
    "user": os.environ.get("DB_USER", "postgres.euvgtrohydgsqiqfskou"),
    "password": os.environ.get("DB_PASS", "zxWrRp?c+^CWL43"),
    "sslmode": "require"
}

def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def uye_sorgula(tel_son10, sifre):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT u.*, d.apartmanid, d.blokadi, d.daireno, a.apartmanadi,
               COALESCE(a.bankaadi, '') AS bankaadi,
               COALESCE(a.hesapsahibi, '') AS hesapsahibi,
               COALESCE(a.iban, '') AS iban
        FROM uyeler u
        JOIN daireler d ON u.daireid = d.daireid
        JOIN apartmanlar a ON d.apartmanid = a.apartmanid
        WHERE RIGHT(REGEXP_REPLACE(u.telefon, '[^0-9]', '', 'g'), 10) = %s
          AND u.mobilsifre = %s AND COALESCE(u.aktif, 1) = 1
        ORDER BY a.apartmanid, d.daireid
    """, (tel_son10, sifre))
    sonuc = cur.fetchall()
    cur.close()
    conn.close()
    return sonuc

@app.route("/", methods=["GET", "POST"])
def giris():
    hata = None
    if request.method == "POST":
        tel = "".join(filter(str.isdigit, request.form["telefon"]))
        sifre = request.form["sifre"].strip()
        if len(tel) >= 10 and uye_sorgula(tel[-10:], sifre):
            session["telefon_son10"] = tel[-10:]
            session["sifre"] = sifre
            return redirect(url_for("panel"))
        hata = "Kayıtlı telefon numarası veya şifre hatalı!"
    return render_template("giris.html", hata=hata)

@app.route("/panel")
def panel():
    if "telefon_son10" not in session:
        return redirect(url_for("giris"))
    tum_daireler = uye_sorgula(session["telefon_son10"], session["sifre"])
    if not tum_daireler:
        session.clear()
        return redirect(url_for("giris"))

    secili_id = request.args.get("daire_id", type=int)
    aktif_uye = next((d for d in tum_daireler if d["daireid"] == secili_id), tum_daireler[0])

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM borchareketleri WHERE daireid = %s ORDER BY donemyil DESC, donemay DESC, borcid DESC", (aktif_uye["daireid"],))
    borclar = cur.fetchall()
    kalan_borc = sum((b["tutar"] - b["odenentutar"]) for b in borclar)

    cur.execute("""
        SELECT COALESCE(SUM(CASE WHEN islemyonu = 1 THEN tutar ELSE 0 END), 0) AS gelir,
               COALESCE(SUM(CASE WHEN islemyonu = 2 THEN tutar ELSE 0 END), 0) AS gider
        FROM kasahareketleri WHERE apartmanid = %s
    """, (aktif_uye["apartmanid"],))
    kasa = cur.fetchone()

    cur.execute("""
        SELECT TO_CHAR(islemtarihi, 'DD.MM.YYYY') AS tarih, kategori, COALESCE(aciklama, '') AS aciklama, tutar
        FROM kasahareketleri WHERE apartmanid = %s AND islemyonu = 2
        ORDER BY islemtarihi DESC, kasaid DESC LIMIT 10
    """, (aktif_uye["apartmanid"],))
    giderler = cur.fetchall()

    cur.execute("SELECT karartarihi, konu, kararmetni FROM karardefteri WHERE apartmanid = %s ORDER BY kararid DESC LIMIT 5", (aktif_uye["apartmanid"],))
    kararlar = cur.fetchall()
    cur.close()
    conn.close()

    return render_template("panel.html", aktif_uye=aktif_uye, tum_daireler=tum_daireler,
                           borclar=borclar, kalan_borc=kalan_borc, kasa=kasa,
                           giderler=giderler, kararlar=kararlar, mesaj=session.pop("mesaj", None))

@app.route("/sifre-degistir", methods=["GET", "POST"])
def sifre_degistir():
    if "telefon_son10" not in session:
        return redirect(url_for("giris"))
    hata = None
    if request.method == "POST":
        eski, yeni, yeni2 = request.form["eski_sifre"].strip(), request.form["yeni_sifre"].strip(), request.form["yeni_sifre2"].strip()
        if eski != session["sifre"]:
            hata = "Mevcut şifreniz hatalı!"
        elif len(yeni) < 4 or yeni != yeni2:
            hata = "Yeni şifre en az 4 karakter olmalı ve tekrarıyla uyuşmalıdır!"
        else:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("UPDATE uyeler SET mobilsifre = %s WHERE RIGHT(REGEXP_REPLACE(telefon, '[^0-9]', '', 'g'), 10) = %s", (yeni, session["telefon_son10"]))
            conn.commit()
            cur.close()
            conn.close()
            session["sifre"] = yeni
            session["mesaj"] = "Şifreniz başarıyla güncellendi."
            return redirect(url_for("panel"))
    return render_template("sifre.html", hata=hata)

@app.route("/cikis")
def cikis():
    session.clear()
    return redirect(url_for("giris"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))

