import time

from appium.webdriver.common.appiumby import AppiumBy

from common import close_driver, connect_driver


APP_NAME = 'GnuCash'
VERSION = 'new'

driver = connect_driver(APP_NAME, VERSION)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='android:id/text1')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

time.sleep(10)

el = driver.find_element(by=AppiumBy.ID, value='android:id/button1')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/options_menu')[0]
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/options_menu')[0]
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/options_menu')[0]
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/options_menu')[0]
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/options_menu')[0]
el.click()
time.sleep(1)

el = driver.find_elements(by=AppiumBy.ID, value='org.gnucash.android:id/title')[1]
el.click()
time.sleep(1)

el = driver.find_element(by=AppiumBy.ID, value='org.gnucash.android:id/btn_save')
el.click()
time.sleep(1)

close_driver(driver, APP_NAME, VERSION)
