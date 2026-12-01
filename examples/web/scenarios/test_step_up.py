from ingots.testing import ProjectTestCase

from .steps import SiteMixin


class StepUpScenario(SiteMixin, ProjectTestCase):
    async def test_a_user_of_no_password_sets_a_pin_after_its_sign_in(self) -> None:
        _, token = await self.new_user()
        # the kinds of the site, then those the user has: proto3 JSON leaves
        # out a list of none
        metadata = await self.ok("metadata")
        kinds = {kind["name"]: kind for kind in metadata["step_up"]["kinds"]}
        self.assertEqual(list(kinds), ["password", "pin"])
        self.assertEqual(kinds["pin"]["pin"], {"min_length": 4, "max_length": 8})
        profile = await self.ok("ownProfile", token=token)
        set_up = [kind["name"] for kind in profile["step_up"].get("kinds", [])]
        # signed up by the code of its email, it has no kind set up: the
        # client leads it to set one, the PIN, right after its sign-in
        self.assertEqual(set_up, [])
        await self.refused(
            "ownPin:set", {"pin": "12a4"}, 400, "PIN_INVALID", token=token
        )
        await self.ok("ownPin:set", {"pin": "2468"}, token=token)
        profile = await self.ok("ownProfile", token=token)
        self.assertEqual(
            profile["step_up"]["kinds"], [{"name": "pin", "locked": False}]
        )
