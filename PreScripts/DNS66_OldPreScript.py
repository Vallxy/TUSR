import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver, long_press


APP_NAME = 'DNS66'
VERSION = 'old'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='org.jak_linux.dns66:id/start_button')
long_press(driver, el, seconds=3)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.jak_linux.dns66:id/start_button')
long_press(driver, el, seconds=3)

close_driver(driver, APP_NAME, VERSION)
