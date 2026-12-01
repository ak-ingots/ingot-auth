from ingots.testing import ProjectTestCase

from .steps import SiteMixin


class StepUpScenario(SiteMixin, ProjectTestCase):
    async def test_a_user_with_no_kind_set_up_is_led_to_set_one_up(self) -> None:
        _, token = await self.new_user()
        # the kinds of the site, then those the user has: proto3 JSON leaves
        # out a list of none
        metadata = await self.ok("metadata")
        profile = await self.ok("ownProfile", token=token)
        kinds = [kind["name"] for kind in metadata["step_up"]["kinds"]]
        set_up = [kind["name"] for kind in profile["step_up"].get("kinds", [])]
        self.assertEqual(kinds, ["password"])
        # signed up by the code of its email, it has no password: before the
        # form of a protected operation, the client leads it to set one up
        self.assertEqual([kind for kind in kinds if kind in set_up], [])
