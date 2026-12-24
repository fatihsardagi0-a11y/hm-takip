"""H&M yeni ürün takibi: yeni ürün çıkınca GitHub issue açar (GitHub bunu e-posta ve uygulama bildirimi olarak iletir)."""
import json, os, re, sys, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = os.environ.get("HM_URL", "https://www2.hm.com/tr_tr/kadin/yeni-urunler/view-all.html")
API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
SAHIP = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
STATE = Path("gorulen.json")
PAGES = 3        # hafızaya alınan sayfa sayısı
ALERT_PAGES = 2  # bildirim üretilen sayfalar (3. sayfadan yukarı kayan eski ürünler elenir)

JS = """els => els.map(a => ({
  href: a.querySelector('a[href*="productpage."]')?.href || '',
  ad: a.querySelector('h2')?.innerText.trim() || '',
  fiyat: (a.innerText.match(/[\\d.]+,\\d{2}\\s*TL/) || [''])[0]}))"""


def bildir(baslik, mesaj, link):
    govde = f"@{SAHIP}\n\n{mesaj}\n\n[H&M'de aç]({link})"
    veri = json.dumps({"title": baslik, "body": govde, "assignees": [SAHIP]}).encode()
    istek = urllib.request.Request(f"{API}/repos/{REPO}/issues", data=veri, headers={
        "Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
        "Content-Type": "application/json"})
    urllib.request.urlopen(istek, timeout=30).close()


def oku():
    urunler = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        sayfa = b.new_page(locale="tr-TR")
        for n in range(1, PAGES + 1):
            r = sayfa.goto(f"{URL}?sort=newProduct&page={n}", wait_until="domcontentloaded", timeout=60000)
            if r is None or r.status >= 400:
                sys.exit(f"H&M sayfayı vermedi (HTTP {r.status if r else '?'}). GitHub'dan erişim engelleniyor olabilir.")
            try:
                sayfa.wait_for_selector('article a[href*="productpage."]', timeout=30000)
            except Exception:
                sys.exit(f"Sayfada ürün bulunamadı: {sayfa.title()!r}")
            for u in sayfa.eval_on_selector_all("article", JS):
                m = re.search(r"productpage\.(\d+)", u["href"])
                if m:
                    urunler.setdefault(m[1], {**u, "sayfa": n})
        b.close()
    return urunler


def main():
    if not (TOKEN and REPO):
        sys.exit("GITHUB_TOKEN veya GITHUB_REPOSITORY eksik.")
    urunler = oku()
    ilk = not STATE.exists()
    eski = [] if ilk else json.loads(STATE.read_text())
    bilinen = set(eski)
    yeni = [k for k in urunler if k not in bilinen]
    haber = [urunler[k] for k in yeni if urunler[k]["sayfa"] <= ALERT_PAGES]
    print(f"{len(urunler)} ürün okundu, {0 if ilk else len(haber)} yeni")
    if ilk:
        bildir("H&M takibi başladı", f"{len(urunler)} ürün kaydedildi. Yeni ürün çıkınca haber vereceğim.", URL)
    elif haber:
        satir = [f"- [{u['ad']}]({u['href']}) {u['fiyat']}".strip() for u in haber[:10]]
        if len(haber) > 10:
            satir.append(f"- ve {len(haber) - 10} ürün daha")
        link = haber[0]["href"] if len(haber) == 1 else f"{URL}?sort=newProduct"
        bildir(f"H&M: {len(haber)} yeni ürün", "\n".join(satir), link)
    if ilk or yeni:
        STATE.write_text(json.dumps((eski + yeni)[-5000:], indent=0))


if __name__ == "__main__":
    main()
