# Between the PCs, version 1

The host listens on TCP port 4777 (or one of the next four). Everything goes through TLS 1.3. After that, both sides
send messages: two numbers of 4 bytes (big-endian), the length of the JSON and of the data after it, then the
JSON and the data. Only pictures have data.

## Finding a host

A client sends `SimpleDisplay: who is a host?` to everybody on UDP port 4777. A host answers:

    {"app": "SimpleDisplay", "version": 1, "name": "DESKTOP", "port": 4777, "digest": "<SHA-256 of its certificate>"}

## The code

The host makes its own certificate. Both sides compute 64 bytes: scrypt of the 6-digit code, with the SHA-256 of the
certificate as the salt (n 32768, r 8, p 1). The client says the first half and the host answers with the second
half. So each knows that the other one knows the code, and that nobody is in between. The client keeps the result
and the digest, and never sends anything to a host with another certificate until the code is typed again.
After 5 wrong codes, nobody gets in for 30 seconds.

## Client to host

    {"type": "hello", "version": 1, "proof": "<64 hex>", "id": "<32 hex>", "name": "LAPTOP", "screens": [...]}
    {"type": "screens", "screens": [[id, name, left, top, width, height, primary], ...]}   when they change
    {"type": "looking", "on": true}                  whether its window shows the pictures
    {"type": "picture", "screen": id} + JPEG         no data takes the picture away
    {"type": "clipboard", "text": "..."}
    {"type": "pong"}

## Host to client

    {"type": "welcome", "proof": "<64 hex>", "name": "DESKTOP"}
    {"type": "denied", "reason": "code"}             also version, wait, full, self
    {"type": "layout", "pcs": [[id, name], ...], "screens": [[pc, id, name, width, height, primary, x, y], ...]}
    {"type": "active", "pc": id, "screen": id}       where the pointer is
    {"type": "wanted", "on": true}                   whether anybody looks at the pictures
    {"type": "picture", "pc": id, "screen": id} + JPEG
    {"type": "clipboard", "text": "..."}
    {"type": "ping"}                                 every second; 8 seconds of silence is the end
    {"type": "bye"}                                  don't come back by yourself

The mouse and the keyboard:

    {"type": "enter"}  {"type": "leave"}             the pointer comes and goes
    {"type": "move", "x": 960, "y": 540}             in the real pixels of the client
    {"type": "button", "button": "left", "down": true}       left, right, middle, x1, x2
    {"type": "wheel", "amount": 120, "sideways": false}
    {"type": "key", "vk": 65, "scan": 30, "extended": false, "down": true}
    {"type": "release"}                              let go of everything
