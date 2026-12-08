# PDC 2027 tippjáték

Flask-alapú, 5–6 főre méretezett tippjáték. Minden meccsnél három választás van: győztes, több 180, magasabb kiszálló. Mindegyik helyes tipp 1 pont. A statisztikai döntetlenekre nincs tipp és nincs pont.

## Helyi indítás

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
set ADMIN_PASSWORD=egy-eros-jelszo   # Windows cmd
# export ADMIN_PASSWORD=egy-eros-jelszo  # Linux/macOS
python init_app.py
flask --app run.py run --debug
```

Nyisd meg: http://127.0.0.1:5000

## Első használat

1. Jelentkezz be `admin` néven az `ADMIN_PASSWORD` értékével.
2. Az Admin oldalon hozd létre az 5–6 játékost.
3. Az Excel frissítése után töltsd fel újra az Admin oldalon.
4. A `#` oszlop stabil meccsazonosító: a már importált soroknál ne változtasd meg.

## Excel-szabályok

Kötelező oszlopok: `#`, `Dátum`, `Szakasz`, `Kezdés`, `Forduló`, `Játékos 1`, `Játékos 2`.
Eredmények: `Győztes`, `Több 180`, `Magasabb kiszálló`. Az érték legyen valamelyik játékos teljes neve; döntetlen tipp nincs. Ha a két statisztikai érték azonos, egyik játékos sem kap pontot az adott kategóriára.

## Online telepítés Railway-re

1. Tedd a projektet privát GitHub repositoryba.
2. Railway: New Project → Deploy from GitHub Repo.
3. Adj hozzá PostgreSQL szolgáltatást.
4. Környezeti változók: `SECRET_KEY`, `DATABASE_URL`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`.
5. Egyszer futtasd a Railway shellben: `python init_app.py`.
6. Generate Domain. A `Procfile` indítja a Gunicorn szervert.

Megjegyzés: az alkalmazás UTC-ként kezeli az Excel `Kezdés` értékét. Ha az Excelben helyi CET/CEST idő van, az importálót ennek megfelelően módosítani kell.
