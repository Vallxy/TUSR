import time

from common import close_driver, connect_driver


APP_NAME = 'Easy_xkcd'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

time.sleep(600)

close_driver(driver, APP_NAME, VERSION)
