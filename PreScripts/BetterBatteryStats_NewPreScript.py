import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'BetterBatteryStats'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='com.asksven.betterbatterystats:id/snackbar_action')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='com.android.settings:id/widget_text1')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='android:id/switch_widget')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='android:id/switch_widget')
el.click()
time.sleep(1)

driver.back()
time.sleep(1)

driver.back()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
