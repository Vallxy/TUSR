import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


# Select all monitored networks and grant usage access permission.
APP_NAME = 'NetworkMonitor'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_elements(by=AppiumBy.ID, value='android:id/title')[4]
el.click()
time.sleep(3)

el = driver.find_element(by=AppiumBy.ACCESSIBILITY_ID, value='More options')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='ca.rmen.android.networkmonitor:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='ca.rmen.android.networkmonitor:id/action_select_all')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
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

driver.back()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
