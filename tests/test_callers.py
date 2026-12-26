import unittest

from tests.metadata.test_metadata import TstProject


class AuthCallerTestCase(unittest.TestCase):
    def test_anyone_may_sign_in_and_up_as_the_toggles_tell(self) -> None:
        # the sign-up by nickname closed by the project; the masks as numbers,
        # so that a flag granted by mistake is seen
        for values, permissions in (
            (
                {},
                {
                    "auth.sign_up": 1,
                    "auth.sign_in": 1,
                    "auth.methods.nickname": 2,
                    "auth.methods.email_code": 3,
                    "auth.metadata": 1,
                },
            ),
            (
                {"AUTH_SIGN_UP_ENABLED": False},
                {
                    "auth.sign_in": 1,
                    "auth.methods.nickname": 2,
                    "auth.methods.email_code": 2,
                    "auth.metadata": 1,
                },
            ),
            (
                {"AUTH_SIGN_IN_EMAIL_CODE_ENABLED": False},
                {
                    "auth.sign_up": 1,
                    "auth.sign_in": 1,
                    "auth.methods.nickname": 2,
                    "auth.methods.email_code": 1,
                    "auth.metadata": 1,
                },
            ),
        ):
            with self.subTest(values=values):
                project = TstProject()
                project.settings.configs.apply(values)
                caller = project.auth.get_caller()
                self.assertEqual((caller.uid, caller.is_root), ("auth.system", False))
                self.assertEqual(caller.permissions, permissions)

    def test_a_signed_in_user_has_the_sign_in_of_the_methods_open(self) -> None:
        # a sign-in checks the profile found has the flag of its method
        project = TstProject()
        methods = project.auth.methods
        flags = {"auth.methods.nickname": 2, "auth.methods.email_code": 2}
        self.assertEqual(methods.get_signed_in_permissions(), flags)
        project.settings.configs.apply({"AUTH_SIGN_IN_EMAIL_CODE_ENABLED": False})
        del flags["auth.methods.email_code"]
        self.assertEqual(methods.get_signed_in_permissions(), flags)
