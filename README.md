# Preorder Hub 3.6 RC 1 — Gaming Hub Update

**[README_3.6.md](README_3.6.md)** — zakres zmian, migracja, testy, ograniczenia i procedura akceptacji. **Nie wdrażaj bezpośrednio na produkcji.** Domyślne `PH36_ENABLED=false` zachowuje zgodność z poprzednim API; aby skorzystać z nowych funkcji na własnym koncie, potrzebna jest migracja i aktywacja na zweryfikowanym środowisku.

Frontend: `v3/` (Ocean Graphite / Ocean Light). Backend: `api_v2.py`, `gaming36.py`, `public_launch.py` (FastAPI, Turso HTTPS). PWA online-first. Nowy schemat: `migrations/0036_gaming_hub.sql`.

Historyczne instrukcje: [DEV1](PH-3.3-DEV1.md), [GUI Preview 1](ADAPTIVE-GUI-PREVIEW1.md), [Public Launch 3.2](README_PUBLIC_LAUNCH.md), [PWA](README_GUI_V3.md). Dotyczą wcześniejszych wydań, nie są zgodą na wdrożenie 3.6.
