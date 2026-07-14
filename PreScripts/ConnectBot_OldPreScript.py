import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'ConnectBot'
VERSION = 'old'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='org.connectbot:id/action_next')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.connectbot:id/action_next')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.connectbot:id/action_next')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.connectbot:id/action_next')
el.click()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
