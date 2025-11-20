# Telegram Trading Bots

This project consists of two interconnected Telegram bots built with Python and the `python-telegram-bot` library. The bots facilitate trading of assets like gold, coins, currencies (e.g., USD, EUR, Tether), and second-hand gold. They integrate with MySQL databases for user and order management, handle voice-to-text conversion for order placement, and support real-time interactions via channels and groups.

- **Bot 1 (Order Management Bot)**: Handles price fetching, spot/limit/second-hand orders, voice processing, and posting to Telegram channels/groups.
- **Bot 2 (Proposal Management Bot)**: Manages price proposals on orders, confirmations, and transaction completions.

## Features
- **Order Types**: Spot (immediate), Limit (conditional), Second-hand gold with photos and descriptions.
- **Voice Recognition**: Uses `speech_recognition` and `pydub` for converting voice messages to text for easy order placement.
- **Database Integration**: MySQL for storing users, orders, and proposals (with locking for concurrency).
- **Security**: Asynchronous handling with locks (`asyncio.Lock`), retry mechanisms (`tenacity`), and environment variables for sensitive data.
- **UI/UX**: Inline keyboards for confirmations, cancellations, and proposals; Jalali date support (`jdatetime`); Persian text reshaping (`arabic_reshaper`, `bidi`).
- **Expiration Handling**: Automatic deletion of expired orders via job queue.

This project demonstrates skills in:
- Asynchronous programming (`asyncio`).
- Telegram API integration.
- Database management (MySQL with `mysql-connector-python`).
- Audio processing and NLP (voice-to-text).
- Error handling and retries.

## Prerequisites
- Python 3.10+.
- MySQL database (create `price_db` and `orders_db` with tables as per code; e.g., `users`, `pending_orders`, `orders`, `proposals`).
- Telegram Bot Tokens (from BotFather).
- FFmpeg installed (for `pydub` audio conversion).

## Installation
1. Clone the repository:
   ```
   git clone https://github.com/yourusername/telegram-trading-bots.git
   cd telegram-trading-bots
   ```

2. Create and activate a virtual environment (optional but recommended):
   ```
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. For each bot (bot1 and bot2):
   - Navigate to the folder: `cd bot1` or `cd bot2`.
   - Install dependencies: `pip install -r requirements.txt`.

4. Copy `.env.example` to `.env` in the root and fill in your values:
   ```
   cp .env.example .env
   ```
   Edit `.env` with your Telegram tokens, DB credentials, etc.

## Running the Bots
- For Bot 1: `cd bot1 && python main.py`
- For Bot 2: `cd bot2 && python main.py`

Bots will poll for updates. Ensure MySQL is running and configured.

## Configuration
- **.env Variables**:
  - `BOT1_TOKEN`, `BOT2_TOKEN`: Telegram bot tokens.
  - `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME_PRICE`, `DB_NAME_ORDERS`: MySQL connection details.
  - Other constants like `CHANNEL_ID`, `DISCUSSION_GROUP_ID`, etc.

- **Database Setup**: Run SQL queries from the code to create tables (e.g., `users`, `pending_orders`, etc.). Use tools like phpMyAdmin.

## Security Notes
- Never commit `.env` or hard-coded secrets (handled by `.gitignore`).
- Use HTTPS for production.
- Rate limiting and locks prevent race conditions in multi-user scenarios.

## Contributing
Fork the repo, create a branch, and submit a PR. For issues, open a ticket.

## License
MIT License. Feel free to use and modify.

For resume purposes: This project was built to showcase full-stack bot development, from API integration to database handling. If you have questions, contact me!