from symbolite import Real
from symbolite import translate
from symbolite.core.function import UnaryFunction
from typing import Any
import types

class MathMLSpecialSymbol(Real):
    pass


class MathMLSymbol(Real):
    pass


# Time derivative of a component. It is replaced when importing the model.
rate_of = UnaryFunction("rate_of", "mathml", output_type=Real)


@translate.register(MathMLSymbol)
def translate_MathMLSymbol(obj: MathMLSymbol, libsl: types.ModuleType) -> Any:
    return translate(Real(obj.__symbolite_info__.value), libsl)

@translate.register(MathMLSpecialSymbol)
def translate_MathMLSymbol(obj: MathMLSpecialSymbol, libsl: types.ModuleType) -> Any:
    return translate(Real(obj.__symbolite_info__.value), libsl)