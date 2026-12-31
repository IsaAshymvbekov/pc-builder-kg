# Сайт на сервере

Нужен сервер с Ubuntu 22.04 или 24.04, памятью от 4 ГБ и открытыми портами 80 и 443. Подходит и обычный процессор, и Arm (бесплатный Oracle).

1. **Адрес.** На [duckdns.org](https://www.duckdns.org) создайте имя и впишите IP сервера. Свой домен: запись `A` на тот же IP.
2. **Данные с компьютера** (по желанию). В папке проекта:
   ```bash
   bash backup.sh
   scp -i КЛЮЧ "$(ls -t backups/*.sql.gz | head -1)" ubuntu@IP:data.sql.gz
   ```
   Если пропустить этот шаг, сервер соберёт каталог сам за несколько часов.
3. **Установка на сервере:**
   ```bash
   curl -fsSL https://raw.githubusercontent.com/IsaAshymvbekov/pc-builder-kg/main/server.sh -o server.sh
   sudo bash server.sh
   ```
   Сертификат https получается и продлевается сам.
4. На компьютере выполните `docker compose stop`, чтобы магазины не читались дважды.

| Команда на сервере, папка `/opt/pc-builder-kg` | Что делает |
|---|---|
| `sudo bash update.sh` | Свежая версия с GitHub |
| `sudo bash backup.sh` | Копия базы. Делается и сама каждую ночь, хранятся семь последних |
| `sudo docker compose logs -f worker` | Сбор цен вживую |

**Сменить адрес:** в `/opt/pc-builder-kg/.env` замените `SITE_DOMAIN`, `CORS_ORIGINS` и `CRAWLER_CONTACT`, затем `sudo bash start.sh`. Старые ссылки перестанут открываться.

**Копии лежат на том же сервере.** Раз в неделю скачивайте последнюю к себе. В ней есть заказы и вход в кабинет, никому её не отправляйте.
