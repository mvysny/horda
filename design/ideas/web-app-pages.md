# The page of a web app that runs in a VM

It goes to the normal browser, which has the developer tools. code-server offers such a page under its
own address, `/proxy/<port>/`, and the normal browser isn't logged in there. Forwarding the app's own
port would avoid that.
