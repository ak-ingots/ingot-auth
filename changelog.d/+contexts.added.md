The contexts of the flows as code, `ingot_auth.contexts`: what a request
gives the sign-up and the sign-in, a unit of attributes in the slot
`context` of the flow, the device and the locale of the client, the IP of
the transport; an application adds its own by a subclass. The start of a
flow takes the values of the client of the purposes consented, `context`
and `consent`, and of the transport, kept by the record of the sign-up and
the session of the sign-in, listed with the sessions; each step of a flow
is the event `AuthStepped` to the listeners `ev_stepped` of the flow; the
metadata lists the contexts; the status `CONTEXT_INVALID`.
