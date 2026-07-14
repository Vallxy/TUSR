import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'OpenBikeSharing'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
el.click()
time.sleep(60)

driver.swipe(540, 1600, 540, 1000)
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='android:id/text1')[0]
el.click()
time.sleep(3)

close_driver(driver, APP_NAME, VERSION)
