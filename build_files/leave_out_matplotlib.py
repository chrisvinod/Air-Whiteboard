import sys
import types

matplotlib = types.ModuleType("matplotlib")
matplotlib.pyplot = types.ModuleType("matplotlib.pyplot")
sys.modules["matplotlib"] = matplotlib
sys.modules["matplotlib.pyplot"] = matplotlib.pyplot
