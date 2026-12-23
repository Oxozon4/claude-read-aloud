![read-aloud: blat kuchenny, plasterki marchewki układają się w falę dźwiękową obok laptopa](docs/banner.png)

# read-aloud: rozmowa z Claude Code po polsku i angielsku

*In English: [README.md](README.md)*

Plugin do Claude Code dla osób, które wolą słuchać niż czytać. Mówisz **„hej Claude”**, dyktujesz, kończysz słowem **„koniec”** i wiadomość wysyła się sama. Odpowiedź jest czytana na głos, gdy tylko Claude skończy. Działa po polsku i po angielsku, także w jednej odpowiedzi.

| System | Czytanie na głos | „hej Claude” |
|---|---|---|
| WSL2 na Windowsie | tak | tak |
| Zwykły Linux | tak, ale skróty trzeba [ustawić samemu](INSTALL.md#plain-linux), a inne klawisze nie przerywają | nie, zamiast tego `/voice tap` w Claude Code |
| Windows bez WSL (PowerShell) | nie, [uruchom Claude Code w WSL2](INSTALL.md#native-windows) | nie |
| macOS | jeszcze nie, [szukam pomocy](https://github.com/Oxozon4/claude-read-aloud/issues) | nie |

Potrzebny Python 3.10+.

## Instalacja

Napisz do Claude Code:

> Zainstaluj https://github.com/Oxozon4/claude-read-aloud według INSTALL.md

Claude poprosi Cię o krok z hasłem `sudo`, język dyktowania i wybór głosu. Ręcznie: te same kroki są w [INSTALL.md](INSTALL.md).

## Powiedz

| Powiedz | Co się stanie |
|---|---|
| „hej Claude” | sygnał i start dyktowania |
| „… koniec” | po chwili ciszy koniec dyktowania, wiadomość idzie do Claude |
| „komenda powtórz” | czyta ostatnią odpowiedź jeszcze raz |
| „komenda czytaj szybkość 1,5” | zmienia szybkość |

Po angielsku: „hey Claude” i „… over and out”. Zdania z „komenda” dyktujesz, więc zacznij od „hej Claude” i zakończ słowem „koniec”.

### W trakcie czytania

Domyślnie wyłączone, bo mikrofon jest wtedy otwarty także podczas czytania. Włączysz to przez `/read-aloud:listen control on`.

| Powiedz | Co się stanie |
|---|---|
| „Claude pauza”, „Claude dalej” | pauza i wznowienie |
| „Claude następny”, „Claude cofnij” | fragment do przodu albo do tyłu |
| „Claude stop” | koniec czytania |
| „Claude powtórz” | cała ostatnia odpowiedź od początku |
| „hej Claude” | pauza i start dyktowania |

Najlepiej w słuchawkach: z głośników lektor zagłusza Twój głos i może sam siebie zawołać. Gdy komenda nie przejdzie, powtórz ją po krótkiej przerwie. Okno terminala musi być aktywne.

## Albo naciśnij

| Skrót | Co się stanie |
|---|---|
| Ctrl+Alt+H | start dyktowania (przerywa też czytanie) albo jego koniec |
| Ctrl+Alt+P | pauza i wznowienie; w czasie pauzy możesz pisać i mówić „hej Claude” |
| Ctrl+Alt+strzałka w prawo | przeskakuje do następnego fragmentu (kilka zdań, do ok. 400 znaków) |
| Ctrl+Alt+strzałka w lewo | czyta fragment od nowa, a na jego początku cofa do poprzedniego |
| dowolny inny klawisz w terminalu | przerywa czytanie |

## Ustawienia

| Wpisz | Co robi |
|---|---|
| `/read-aloud:read` | włącza i wyłącza czytanie (domyślnie wyłączone) |
| `/read-aloud:read voices` | panel z odsłuchem głosów i suwakiem szybkości |
| `/read-aloud:read speed 1.3` | szybkość od 0,5 do 2 (domyślnie 1,2) |
| `/read-aloud:listen` | włącza i wyłącza „hej Claude” (domyślnie wyłączone) |

Gdy czytanie jest włączone, plugin prosi Claude'a, żeby pisał na słuch: najpierw wniosek, krótko, bez tabel. Twoje własne zasady co do formy mają pierwszeństwo.

Nie musisz słuchać do końca: gdy wiesz już dość, zacznij odpowiadać. Dwie strony tekstu (3600 znaków) to ok. 3 minuty przy szybkości 1,3.

![Panel głosów: suwak szybkości i karty głosów Microsoft i Piper z przyciskami odsłuchu i wyboru](docs/panel.png)

Głosy lokalne pobierają się przy pierwszym odsłuchu albo wyborze. `setup.sh --all-voices` pobiera wszystkie naraz (ok. 900 MB).

Kilka sesji ma wspólnego lektora: nowa odpowiedź przerywa czytaną, a „powtórz” pamięta tylko ostatnią.

## Prywatność

- „Hej Claude” rozpoznaje Twój komputer. Mikrofon jest otwarty tylko wtedy, gdy nasłuch jest włączony, aktywne jest okno terminala lub edytora i nic nie jest czytane. Po `control on` jest otwarty także w czasie czytania.
- Dyktowanie to funkcja Claude Code: dźwięk idzie do Anthropic.
- Głosy Piper (domyślnie Justyna) działają lokalnie. Głosy Microsoft (np. Zofia) dostają przez internet treść każdej odpowiedzi.
