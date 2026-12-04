# ADK loads the agent from here. The Shopify scripts only need requests, so skip it when ADK isn't installed.
try:
    from . import agent
except ImportError:
    pass
