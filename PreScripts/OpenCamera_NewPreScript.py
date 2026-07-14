# -*- coding:utf8 -*-
import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'OpenCamera'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
el.click()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
