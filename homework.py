import logging
import os
import requests
import sys
import time

from dotenv import load_dotenv
from telebot import TeleBot

load_dotenv()

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}
PAYLOAD = {'from_date': 0}


HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(filename='main.log', mode='w', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def check_tokens():
    """Проверяет доступность переменных окружения."""
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'TELEGRAM_TOKEN': TELEGRAM_TOKEN,
        'TELEGRAM_CHAT_ID': TELEGRAM_CHAT_ID
    }
    missing = [name for name, value in tokens.items() if not value]
    if missing:
        logger.critical(
            f'Отсутствуют переменные окружения: {", ".join(missing)}')
        return False
    return True


def send_message(bot, message):
    """Отправляет сообщение в Telegram чат."""
    try:
        bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
        logger.debug('Сообщение отправлено')
    except Exception as error:
        logger.error(f'Ошибка при отправке сообщения: {error}')


def get_api_answer(timestamp):
    """Делает запрос к единственному эндпоинту API-сервиса."""
    try:
        response = requests.get(
            ENDPOINT, headers=HEADERS, params={'from_date': timestamp}
        )
        if response.status_code != 200:
            logger.error(
                f'API вернул код {response.status_code}: {response.text}')
            raise requests.HTTPError(
                f"API вернул код {response.status_code}: {response.text}"
            )
        logger.debug('Ответ получен')
        return response.json()
    except Exception as error:
        logger.error(f'Ошибка при запросе к API: {error}')
        raise ConnectionError(f'Ошибка при запросе к API: {error}')


def check_response(response):
    """Проверяет ответ API на корректность."""
    if not isinstance(response, dict):
        logger.error('Ответ API не является словарём')
        raise TypeError('Ответ API должен быть словарем')
    response_homeworks = response.get('homeworks')
    if not isinstance(response_homeworks, list):
        logger.error('Ответ API не содержит список домашних работ')
        raise TypeError('Ответ API должен содержать список домашних работ')
    for element in response_homeworks:
        if not isinstance(element, dict):
            logger.error(f'{element} не является словарем')
            raise TypeError(f'{element} не является словарем')


def parse_status(homework):
    """Извлекает из информации о домашней работе статус этой работы."""
    if 'homework_name' not in homework:
        error_msg = 'В ответе API отсутствует ключ "homework_name"'
        logger.error(error_msg)
        raise KeyError(error_msg)
    homework_name = homework['homework_name']
    if 'status' not in homework:
        error_msg = 'В ответе API отсутствует ключ "status"'
        logger.error(error_msg)
        raise KeyError(error_msg)
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        error_msg = f'Неизвестный статус домашней работы: "{status}"'
        logger.error(error_msg)
        raise ValueError(error_msg)
    verdict = HOMEWORK_VERDICTS.get(homework.get('status'))
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    if not check_tokens():
        logger.critical('Отсутствует одна или несколько переменных окружения')
        raise ValueError('Отсутствует одна или несколько переменных окружения')
    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    logger.debug('Бот запущен')
    while True:
        try:
            response = get_api_answer(timestamp)
            check_response(response)
            homeworks = response.get('homeworks', [])
            if homeworks:
                status_message = parse_status(homeworks[0])
                send_message(bot, status_message)
            else:
                logger.debug('Нет новых статусов домашних работ')
            timestamp = response.get('current_date', timestamp)
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logger.error(message)
            send_message(bot, message)
        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
