# -*- coding:utf8 -*-
import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'WhoHasMyStuff'
VERSION = 'old'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ACCESSIBILITY_ID, value='More options')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='android:id/title')[1]
el.click()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
