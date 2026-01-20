import telebot
import sqlite3
import os

# ========== НАСТРОЙКИ ==========
# Токен будет браться из переменной окружения RAILWAY
TOKEN = os.environ.get('TOKEN') or '8587951176:AAHNTVmA-HkrCPeRljCk6K2KcWskP7fks0M'
bot = telebot.TeleBot(TOKEN)
DATABASE_NAME = 'poker.db'

# ========== РАБОТА С БАЗОЙ ДАННЫХ ==========
def init_db():
    """Создаёт базу данных и таблицы, если их нет."""
    conn = sqlite3.connect(DATABASE_NAME)
    cur = conn.cursor()

    cur.execute('''
        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            balance REAL DEFAULT 0
        )
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_name TEXT NOT NULL,
            type TEXT NOT NULL,
            amount REAL NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    conn.commit()
    conn.close()
    print(f"✅ База данных {DATABASE_NAME} готова.")

def execute_query(query, args=(), fetchone=False, fetchall=False):
    """Универсальная функция для запросов к БД."""
    conn = sqlite3.connect(DATABASE_NAME)
    cur = conn.cursor()
    cur.execute(query, args)
    result = None
    if fetchone:
        result = cur.fetchone()
    elif fetchall:
        result = cur.fetchall()
    conn.commit()
    conn.close()
    return result

# ========== КОМАНДЫ БОТА ==========
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "🃏 Привет! Я бот для учёта денег в покере.\nИспользуй /help для списка команд.")

@bot.message_handler(commands=['help'])
def send_help(message):
    help_text = """
📋 <b>Доступные команды:</b>

/start - Приветствие
/help - Справка
/newgame - 🆕 НАЧАТЬ НОВУЮ ИГРУ (очистить все данные!)

<b>Игроки:</b>
/addplayer [Имя] [Сумма] - Добавить игрока
/listplayers - 📊 Список всех игроков

<b>Операции:</b>
/buyin [Имя] [Сумма] - Докупить фишек
/cashout [Имя] [Сумма] - Сдать фишки

<b>Расчёт:</b>
/calculate - 🧮 Посчитать, кто кому должен

<b>Примеры:</b>
<code>/addplayer Вася 1000</code>
<code>/cashout Вася 3000</code>
<code>/calculate</code>
    """
    bot.send_message(message.chat.id, help_text, parse_mode='HTML')

@bot.message_handler(commands=['newgame'])
def new_game(message):
    execute_query("DELETE FROM players")
    execute_query("DELETE FROM transactions")
    bot.reply_to(message, "✅ Все данные очищены. Можно начинать новую игру!")

@bot.message_handler(commands=['addplayer'])
def add_player(message):
    try:
        parts = message.text.split()
        if len(parts) != 3:
            raise ValueError
        name = parts[1]
        start_amount = float(parts[2])
        execute_query("INSERT INTO players (name, balance) VALUES (?, ?)", (name, start_amount))
        execute_query("INSERT INTO transactions (player_name, type, amount) VALUES (?, 'start', ?)", (name, start_amount))
        bot.reply_to(message, f"✅ Игрок <b>{name}</b> добавлен со стартовым взносом <b>{start_amount}</b> руб.", parse_mode='HTML')
    except ValueError:
        bot.reply_to(message, "❌ Формат: /addplayer Имя Сумма")
    except sqlite3.IntegrityError:
        bot.reply_to(message, f"❌ Игрок <b>{name}</b> уже существует.", parse_mode='HTML')

@bot.message_handler(commands=['listplayers'])
def list_players(message):
    players = execute_query("SELECT name, balance FROM players ORDER BY name", fetchall=True)
    if not players:
        bot.reply_to(message, "📭 Список игроков пуст.")
        return
    response = "📊 <b>Текущие балансы:</b>\n"
    for name, balance in players:
        response += f"• {name}: <b>{balance}</b> руб.\n"
    bot.send_message(message.chat.id, response, parse_mode='HTML')

@bot.message_handler(commands=['buyin'])
def buyin(message):
    try:
        parts = message.text.split()
        if len(parts) != 3:
            raise ValueError
        name = parts[1]
        amount = float(parts[2])
        player = execute_query("SELECT balance FROM players WHERE name = ?", (name,), fetchone=True)
        if not player:
            bot.reply_to(message, f"❌ Игрок <b>{name}</b> не найден.", parse_mode='HTML')
            return
        execute_query("UPDATE players SET balance = balance + ? WHERE name = ?", (amount, name))
        execute_query("INSERT INTO transactions (player_name, type, amount) VALUES (?, 'buy', ?)", (name, amount))
        new_balance = player[0] + amount
        bot.reply_to(message, f"✅ <b>{name}</b> докупил на <b>{amount}</b> руб.\nБаланс: <b>{new_balance}</b> руб.", parse_mode='HTML')
    except ValueError:
        bot.reply_to(message, "❌ Формат: /buyin Имя Сумма")

@bot.message_handler(commands=['cashout'])
def cashout(message):
    try:
        parts = message.text.split()
        if len(parts) != 3:
            raise ValueError
        name = parts[1]
        amount = float(parts[2])
        player = execute_query("SELECT balance FROM players WHERE name = ?", (name,), fetchone=True)
        if not player:
            bot.reply_to(message, f"❌ Игрок <b>{name}</b> не найден.", parse_mode='HTML')
            return
        execute_query("UPDATE players SET balance = balance - ? WHERE name = ?", (amount, name))
        execute_query("INSERT INTO transactions (player_name, type, amount) VALUES (?, 'cashout', ?)", (name, amount))
        new_balance = player[0] - amount
        bot.reply_to(message, f"✅ <b>{name}</b> сдал на <b>{amount}</b> руб.\nБаланс: <b>{new_balance}</b> руб.", parse_mode='HTML')
    except ValueError:
        bot.reply_to(message, "❌ Формат: /cashout Имя Сумма")

@bot.message_handler(commands=['calculate'])
def calculate(message):
    players = execute_query("SELECT name FROM players", fetchall=True)
    if not players:
        bot.reply_to(message, "❌ Нет данных об игроках.")
        return
    
    results = []
    for (player_name,) in players:
        expenses = execute_query(
            "SELECT SUM(amount) FROM transactions WHERE player_name = ? AND type IN ('start', 'buy')",
            (player_name,),
            fetchone=True
        )[0] or 0.0
        income = execute_query(
            "SELECT SUM(amount) FROM transactions WHERE player_name = ? AND type = 'cashout'",
            (player_name,),
            fetchone=True
        )[0] or 0.0
        net_result = income - expenses
        results.append((player_name, net_result))
    
    debtors = []
    creditors = []
    for name, net in results:
        if net < -0.01:
            debtors.append((name, abs(net)))
        elif net > 0.01:
            creditors.append((name, net))
    
    if not debtors or not creditors:
        bot.reply_to(message, "✅ Все расчёты сведены. Никто никому не должен!")
        return
    
    response = "🧮 <b>Результаты расчётов:</b>\n"
    i, j = 0, 0
    while i < len(debtors) and j < len(creditors):
        debtor_name, debt = debtors[i]
        creditor_name, credit = creditors[j]
        amount = min(debt, credit)
        response += f"• <b>{debtor_name}</b> → <b>{creditor_name}</b>: <code>{amount:.2f}</code> руб.\n"
        debtors[i] = (debtor_name, debt - amount)
        creditors[j] = (creditor_name, credit - amount)
        if debt - amount <= 0.01:
            i += 1
        if credit - amount <= 0.01:
            j += 1
    
    bot.send_message(message.chat.id, response, parse_mode='HTML')

# ========== ЗАПУСК ==========
if __name__ == '__main__':
    print("🔄 Запуск бота для покера...")
    init_db()
    print("✅ Бот запущен и слушает сообщения...")
    bot.infinity_polling()