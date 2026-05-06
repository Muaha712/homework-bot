import logging
import os
import sys
import time
from http import HTTPStatus

import requests
from dotenv import load_dotenv
from telebot import TeleBot, apihelper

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


def check_tokens():
    """Проверяет доступность переменных окружения."""
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'TELEGRAM_TOKEN': TELEGRAM_TOKEN,
        'TELEGRAM_CHAT_ID': TELEGRAM_CHAT_ID
    }
    missing = [name for name, value in tokens.items() if not value]
    if missing:
        logging.critical(
            f'Отсутствуют переменные окружения: {"", "".join(missing)}')
        return False
    return True


def send_message(bot, message):
    """Отправляет сообщение в Telegram чат."""
    try:
        logging.debug(f'Отправка сообщения: {message}')
        bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
        logging.debug('Сообщение отправлено')
    except (apihelper.ApiException, requests.RequestException) as error:
        exception_type = type(error).__name__
        logging.error(f'Сработало исключение {exception_type}: {error}')


def get_api_answer(timestamp):
    """Делает запрос к единственному эндпоинту API-сервиса."""
    logging.debug(
        'Запрос к API.'
        f'Параметры: ENDPOINT: {ENDPOINT},'
        f'params: {timestamp}'
    )
    try:
        response = requests.get(
            ENDPOINT, headers=HEADERS, params=timestamp
        )
        logging.debug('Ответ получен')
    except requests.RequestException as error:
        raise ConnectionError(
            f'Ошибка при запросе к API: {error}'
            f'Параметры: ENDPOINT: {ENDPOINT}'
            f'params: {timestamp}'
        )
    if response.status_code != HTTPStatus.OK:
        raise ValueError(
            f'API вернул код {response.status_code}: {response.text}'
        )
    return response.json()


def check_response(response):
    """Проверяет ответ API на корректность."""
    logging.debug('Проверка ответа API')
    if not isinstance(response, dict):
        raise TypeError(
            'Ответ API должен быть словарем.'
            f'Получили: {type(response)}')
    if 'homeworks' in response:
        response_homeworks = response.get('homeworks')
    if not isinstance(response_homeworks, list):
        raise TypeError(
            'Ответ API должен содержать список домашних работ.'
            f'Получили: {type(response_homeworks)}')
    logging.debug('Ответ API корректен')


def parse_status(homework):
    """Извлекает из информации о домашней работе статус этой работы."""
    logging.debug('Парсинг статуса домашней работы')
    if not isinstance(homework, dict):
        raise TypeError(
            'Ожидался словарь с данными о домашней работе.'
            f'Получили: {type(homework)}'
        )
    if 'homework_name' not in homework:
        raise KeyError('В ответе API отсутствует ключ "homework_name"')
    homework_name = homework['homework_name']
    if 'status' not in homework:
        raise KeyError('В ответе API отсутствует ключ "status"')
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(f'Неизвестный статус домашней работы: "{status}"')
    verdict = HOMEWORK_VERDICTS.get(homework.get('status'))
    result = f'Изменился статус проверки работы "{homework_name}". {verdict}'
    logging.debug(result)
    return result


def main():
    """Основная логика работы бота."""
    if not check_tokens():
        raise ValueError('Отсутствует одна или несколько переменных окружения')
    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    logging.debug('Бот запущен')
    last_error_message = ''
    while True:
        try:
            response = get_api_answer(timestamp)
            check_response(response)
            homeworks = response.get('homeworks', [])
            if homeworks:
                status_message = parse_status(homeworks[0])
                send_message(bot, status_message)
                last_error_message = ''
            else:
                logging.debug('Нет новых статусов домашних работ')
            if 'current_date' in response:
                timestamp = response.get('current_date', timestamp)
            else:
                timestamp = int(time.time())
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error(message)
            if message != last_error_message:
                send_message(bot, message)
                last_error_message = message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - '
        '%(name)s - '
        '%(levelname)s - '
        '%(funcName)s  - '
        '%(lineno)s - '
        '%(message)s',
        handlers=[
            logging.FileHandler(
                filename='main.log', mode='w', encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    main()
