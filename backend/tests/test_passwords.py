import unittest
from passwords import create,verify,password_input,username,ITERATIONS

class PasswordTests(unittest.TestCase):
    def test_salted_strong_credentials_and_wrong_password(self):
        first=create('synthetic-test-password-one');second=create('synthetic-test-password-one')
        self.assertNotEqual(first['salt_hex'],second['salt_hex'])
        self.assertNotEqual(first['hash_hex'],second['hash_hex'])
        self.assertEqual(first['iterations'],600000)
        self.assertTrue(verify('synthetic-test-password-one',first))
        self.assertFalse(verify('synthetic-test-password-two',first))
    def test_input_limits(self):
        for value in [None,'short','x'*129]:
            with self.assertRaises(ValueError):password_input(value)
        for value in [None,'BAD USER','a','a'*33]:
            with self.assertRaises(ValueError):username(value)
        self.assertEqual(username('tester_1'),'tester_1')
