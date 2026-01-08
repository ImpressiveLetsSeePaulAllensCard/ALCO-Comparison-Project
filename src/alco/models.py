''' 
Typed data structures
Common structured objects to pass around cleanly
Helpful for logging
identifies columns / header name
Indicates changed or unchanged status
helpful for logging
'''
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class UpdateResult:
    institution: str
    header: str
    old: Optional[float]
    new: Optional[float]
    status: str  # increase | decrease | no_change | added | removed | missing_header
