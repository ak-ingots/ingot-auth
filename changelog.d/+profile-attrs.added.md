The attributes of a profile as code, `ingot_auth.profiles.attrs`: an
attribute a unit in a slot of the profiles, `BaseAuthProfileAttrUnit`, its
value in the document of the profile, its flags, `CAN_READ_OWN`,
`CAN_SET_OWN`, `CAN_SET`, its operations, its policies and its event
`ev_changed`; the catalogue gives the name to show,
`AuthDisplayNameAttrUnit`. Over gRPC the service `Attrs` of
`ingot_auth.api.profiles.attrs.v1`, over HTTP
`AuthStarletteOwnProfileAttrsEndpoint`; the values in the profile of the
caller and its hash, the attributes in the metadata.
