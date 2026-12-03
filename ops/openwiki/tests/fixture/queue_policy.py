MAX_PENDING = 7
SUCCESS_MARKER = "ARCHIVE_READY"

def eligible_to_enqueue(pending):
    return 0 <= pending < MAX_PENDING
