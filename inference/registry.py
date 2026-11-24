from inference.nnunet_predictor import NNUNetPredictor


PREDICTORS = {"nnunet": NNUNetPredictor}


def create_predictor(name, *args, **kwargs):
    try:
        return PREDICTORS[name](*args, **kwargs)
    except KeyError as exc:
        raise ValueError(f"Unsupported predictor: {name}") from exc
