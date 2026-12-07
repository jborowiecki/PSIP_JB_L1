import unittest

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from mini_qgis.gui.login_window import LoginView


class LoginTests(unittest.TestCase):
    # Tworzę i konfiguruję elementy interfejsu: cls.app.
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    # Łączy zdarzenia interfejsu z funkcjami obsługi.
    def setUp(self):
        self.login = LoginView()
        self.entered = []
        self.login.entered.connect(self.entered.append)

    # Zamyka dany zasób, okno albo strumień.
    def tearDown(self):
        self.login.close()
        self.login.deleteLater()
        self.app.processEvents()

    # Testuje zachowanie: invalid credentials do not open workspace; nie jest funkcją normalnego działania aplikacji.
    def test_invalid_credentials_do_not_open_workspace(self):
        for username, password in [('', ''), ('psip', ''), ('', 'psip'),
                                   ('psip', 'wrong'), ('wrong', 'psip'),
                                   ('PSIP', 'psip'), ('psip', 'PSIP'),
                                   (' psip', 'psip'), ('psip', 'psip ')]:
            with self.subTest(username=username, password=password):
                self.login.username.setText(username)
                self.login.password.setText(password)
                QTest.mouseClick(self.login.findChild(QPushButton), Qt.MouseButton.LeftButton)
                self.assertEqual(self.entered, [])
                self.assertTrue(self.login.error.text())
                self.assertEqual(self.login.password.text(), '')

    def test_valid_credentials_work_with_button_and_enter(self):
        for trigger in ['button', 'username', 'password']:
            with self.subTest(trigger=trigger):
                # Wywołuje funkcję lub metodę self.login.enter.
                self.login.enter()  # A failed attempt must not block the next login.
                self.login.username.setText('psip')
                self.login.password.setText('psip')
                if trigger == 'button':
                    QTest.mouseClick(self.login.findChild(QPushButton), Qt.MouseButton.LeftButton)
                else:
                    QTest.keyClick(getattr(self.login, trigger), Qt.Key.Key_Return)
                self.assertEqual(self.entered[-1:], ['psip'])
                self.assertEqual(self.login.error.text(), '')
                # Sprawdza oczekiwany warunek testu; niezgodność oznacza niezaliczony test.
                self.assertEqual(self.login.password.text(), '')
        # Sprawdza oczekiwany warunek testu; niezgodność oznacza niezaliczony test.
        self.assertEqual(len(self.entered), 3)

    # Testuje zachowanie: reset clears credentials and error; nie jest funkcją normalnego działania aplikacji.
    def test_reset_clears_credentials_and_error(self):
        self.login.username.setText('wrong')
        self.login.password.setText('wrong')
        self.login.enter()
        self.login.reset()
        self.assertEqual(self.login.username.text(), '')
        self.assertEqual(self.login.password.text(), '')
        self.assertEqual(self.login.error.text(), '')
        self.login.enter()
        self.assertEqual(self.entered, [])


# Uruchamia program przy bezpośrednim wywołaniu pliku.
if __name__ == '__main__':
    unittest.main()
