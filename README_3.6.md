# Preorder Hub 3.6 RC 1 — Gaming Hub Update

**Status: GO dla lokalnego demo i testów staging. HOLD dla produkcji.**
Wersja zintegrowana rozwinięta z zaakceptowanego Adaptive GUI Preview 1, nie automatycznie wdrożona na GitHub/Render/Cloudflare/Turso. Ocean Graphite pozostaje domyślny.

## Zmiany 3.3–3.6

| Etap | Zakres |
|---|---|
| Adaptive GUI Preview 2 | Personalizacja sześciu kafelków: kolejność (przyciski góra/dół), widoczność i szerokość, osobne preferencje konta i klasy szerokości ekranu, trzy gęstości, Ocean Light i motyw systemowy, globalna wyszukiwarka, galeria/lista/tabela kolekcji. |
| Data Integrity | Transakcyjne archiwum ofert przy przenoszeniu preorderu, rzeczywiste zakupy w oddzielnej tabeli, grosze jako liczby całkowite, nieznane wartości jako NULL. Losowe wersje rekordów przy modyfikacjach i konflikt HTTP 409 dla nieaktualnych zapisów/usuwań. |
| Security | Dostęp 15 minut; nieprzesuwalny limit sesji 7 dni; rotowane losowe tokeny odświeżania, w bazie tylko SHA-256 tokenów; unieważnienie bieżącej lub wszystkich sesji; sessionStorage w nowym trybie (nie jest to HttpOnly); CSP statycznych zasobów, no-store API. |
| Collection 2.0 | Bezpośrednie dodawanie i edycja, fizyczna/cyfrowa/Game-Key Card/nieokreślona, edycja, DLC, lokalizacje pudełek/nośników, filtr platformy/formatu/statusu, import i eksport metadanych JSON. |
| Smart Preorder | Planowany, zamówiony, wysłany, odebrany, anulowany; termin dostawy i filtrowanie; archiwum zapisanych ofert oraz obserwacje cen; ewidencja rzeczywistej ceny, sklepu, numeru zamówienia i daty zakupu. |
| Play Center | Backlog, w trakcie, ukończona, wstrzymana, porzucona; postęp, preferowana długość sesji, gatunek, potwierdzony offline, rejestr sesji i czasu, Smart Play z deterministycznym rankingiem bez usług AI. |

## Najpierw test, nie wdrażaj bezpośrednio na main

Samodzielny plik HTML udostępniony osobno pokazuje funkcje na fikcyjnych danych. Zmiany w grach w demo są w pamięci, preferencje zapisują się lokalnie, jeśli przeglądarka na to pozwala. Nie korzysta z Turso ani Rendera. Pełny kod aplikacji jest w ZIP.

### 1. Osobna gałąź i środowisko staging

Rozpakuj kod do osobnego katalogu. Zrób gałąź `dev/3.6-rc1` opartą na Twoim aktualnym repozytorium i porównaj zmiany (nie nadpisuj nowszych zmian na GitHubie). Repozytorium źródłowe to snapshot 3.2.2 z 24.11.2026 oraz wcześniejsze zaakceptowane DEV1/GUI P1. Skonfiguruj osobny backend Render i osobny adres frontendu; w `v3/config.js` ustaw adres testowego API, w `api_v2.py` dodaj dokładny origin staging do CORS, w `_headers` dopasuj `connect-src` do staging API. Nie kopiuj rzeczywistych sekretów do repozytorium. Użyj osobnej bazy i syntetycznych kont. Nie konfiguruj produkcyjnego Telegrama na staging.

### 2. Baza danych (ważne)

- Na istniejącej bazie najpierw sprawdź rzeczywisty schemat (`migrations/inspect_existing_readonly.sql`). Schemat referencyjny jest rekonstrukcją, nie kopią produkcji. W szczególności sprawdź identyfikatory `games.id`, `collections.id`, `store_offers.id`, `store_offers.game_id` i pola właściciela.
- Przygotuj zweryfikowaną kopię zapasową, procedurę odtworzenia oraz bazę staging. Wstrzymaj zapisy podczas właściwej migracji. Nie uruchamiaj `0001_reference_baseline.sql` na istniejącej bazie. Public Launch i Telegram mają swoje wcześniejsze migracje; nie zmieniaj ich bez potrzeby.
- Na staging uruchom **w całości w jednej transakcji** `migrations/0036_gaming_hub.sql` za pomocą narzędzia SQL obsługującego docelowy Turso/libSQL. Skrypt tworzy 6 dodatkowych tabel, indeksy i 9 triggerów; wypełnia metadane aktualnych gier, nie zmienia cen ani starych rekordów. Sprawdź `migrations/0036_verify_readonly.sql`: brak brakujących metadanych i komplet triggerów.
- Migracja jest powtarzalna na testowym SQLite, ale istniejąca produkcja wymaga odrębnej akceptacji. Nie uruchamiaj fragmentów skryptu przypadkowo w kilku niezależnych transakcjach.
- Dopiero po migracji ustaw w backendzie staging `PH36_ENABLED=true` i uruchom go ponownie. Domyślna wartość `false` zachowuje zgodność starego API, lecz nie uruchamia nowych funkcji. Metadane i triggery działają od migracji, nawet przed aktywacją. Nie ma automatycznej migracji przy starcie.
- Sprawdź `/ping`, `/health/live`, `/health/ready` (200, z wymaganymi tabelami, kolumnami i triggerami). Zweryfikuj logowanie, zmianę wersji, przeniesienie preorderu, zapis zakupu, konto B, eksport/usuwanie danych, wylogowanie i restart Rendera.
- Przy aktywacji 3.6 stare tokeny JWT są odrzucane, a stare klienty nie mają obowiązkowych wersji rekordów. Aktualizuj frontend i backend razem w kontrolowanym oknie serwisowym; użytkownicy muszą zalogować się ponownie. Zaktualizuj PWA i sprawdź nagłówki CSP w rzeczywistej odpowiedzi CDN. Dopiero po akceptacji staging planuj produkcję.

Dla nowych, pustych baz **lokalnych**: `python tools/init_reference_db.py --gaming36 /tmp/preorderhub-reference36.sqlite`. Narzędzie odmawia nadpisania pliku; jest przeznaczone do testów schematu, nie do uruchomienia produkcyjnego backendu bez Turso. Testy niżej używają transportu symulującego Hrana HTTPS.

### 3. Testy lokalne

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q tests/test_preorder_https.py tests/test_foundation.py tests/test_deployment_paths.py tests/test_gaming36.py
node tests/pwa_logic.test.cjs
node tests/redirects.test.cjs
node tests/recovery.test.cjs
python -m playwright install chromium
python tests/test_browser_inline.py
python -m pytest -q tests/test_gaming36_browser.py
python tests/test_adaptive_gui.py
python tests/test_gaming36_viewports.py
PH36_TEST_ROUTED_HTTPS=1 python -m pytest -q tests/test_gaming36_browser.py
```

Ostatnia komenda dodatkowo wykonuje testy routowanego HTTPS/CSP; w środowisku roboczym nawigacja Chromium jest blokowana (`ERR_BLOCKED_BY_ADMINISTRATOR`). Test inline używa faktycznego kodu GUI i API z mostem testowym, ale nie jest testem prawdziwego HTTPS/CORS/nagłówków CDN ani natywnej PWA. Workflow GitHub Actions jest skonfigurowany; nie był uruchomiony na GitHubie. Nie wykonano budowy obrazu Docker ani skanu aktualnych CVE zależności.

### 4. Semantyka danych i ograniczenia

- Historia przed wersją 3.6 nie jest odtwarzana z powietrza. Cena ofertowa nie jest ceną zakupu. Przeniesienie starego preorderu archiwizuje jego aktualne oferty; historia obserwacji cen obejmuje zapisy po migracji. Zakup z ceną nieznaną nie zwiększa sumy rzeczywistych wydatków. Cena 0 PLN jest dopuszczalna i różna od braku ceny. Usunięcie gry z kolekcji usuwa jej sesje, lecz pozostawia zapisy zakupów w Zakupach, które można usuwać osobno. Nie ma automatycznego scrapowania sklepów.
- Status zamówienia jest niezależny od przełącznika budżetu; anulowanie nie ukrywa automatycznie pozycji w kosztorysie. Użytkownik może wyłączyć ją z budżetu. Dostawy są wprowadzane ręcznie, brak integracji ze sklepem/kurierem.
- Lokalizacja pudełka i kartridża, edycja i DLC to pola tekstowe, a nie odrębny katalog szuflad, rezerwacja slotów ani baza kodów kreskowych. Można mieć kilka egzemplarzy gry; import JSON pomija zgodne kombinacje tytuł/platforma/format/edycja (maks. 200 na import). Eksport kolekcji przenosi jej metadane; pełne dane zakupów i sesji wchodzą do istniejącego eksportu konta, jeśli Public Launch jest włączony. Nie ma importu Steam/Nintendo.
- Smart Play filtruje bibliotekę po platformie, czasie, gatunku i offline (tylko potwierdzonym), preferuje rozpoczęte gry i wyklucza ukończone/porzucone. To lokalny ranking na podstawie wpisanych danych, nie AI ani integracja z historią konsoli. Sesje grania rejestruje się ręcznie.
- Preferencje interfejsu są lokalne dla konta i grupy rozmiaru okna (mobile/tablet/desktop/wide). Brak synchronizacji preferencji między różnymi przeglądarkami. Zmiana pozycji odbywa się przyciskami, nie metodą przeciągnij i upuść. Motyw jasny jest dodatkowy, domyślny pozostaje Ocean Graphite.
- Tryb nowej autoryzacji eliminuje długowieczne JWT w localStorage, ale sessionStorage pozostaje dostępne dla skryptów tej samej domeny. CSP ogranicza wektory XSS, lecz nie gwarantuje odporności na wszystkie ataki. Sesje sklonowane przez mechanizmy duplikacji karty mogą wymagać ponownego logowania po rotacji. Rate limiting jest per-worker; brak rozproszonego limitowania, MFA i odzyskiwania hasła. Sesje wygasają po 7 dniach, nie są nieograniczone. Nie zatwierdzono jeszcze produkcyjnej konfiguracji Cloudflare/Render.
- Zachowano dotychczasowe API IGDB, Telegram, rejestrację, admin, PWA online-first i planowanie premier. Nie wprowadzano funkcji 3.7–4.0, płatnego AI ani nowych usług hostingowych.

### 5. Rollback

Nie usuwaj nowych tabel ani triggerów jako doraźnej naprawy. Zatrzymaj ruch zapisujący. Jeśli nie uruchomiono nowej wersji dla użytkowników, można pozostawić migrację addytywną i wyłączyć `PH36_ENABLED`; przeanalizuj zachowanie triggerów. Jeśli użytkownicy zapisali dane 3.6, zwykłe cofnięcie do 3.2 może przestać zachowywać historię zakupów przy przenoszeniu gier; potrzebne są eksport, uzgodnienie danych i kontrolowana naprawa. Przy wyłączeniu nowego trybu stare tokeny mogą ponownie stać się ważne, jeżeli klucz JWT pozostał ten sam; zmień klucz w kontrolowanym oknie oraz zakończ nowe sesje, bez ujawniania sekretów. Odtworzenie backupu jest ostatecznością i może utracić zapisy wykonane po backupie; nie wykonuj automatycznie. Decyzja o produkcji dopiero po weryfikacji staging i realnych urządzeń.
