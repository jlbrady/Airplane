from flight_tracker.settings import DEFAULT_OBSERVER


def describe_observer() -> str:
    return (
        f"Observer: {DEFAULT_OBSERVER.address} "
        f"(lat={DEFAULT_OBSERVER.latitude}, lon={DEFAULT_OBSERVER.longitude}), "
        f"view bearing={DEFAULT_OBSERVER.view_bearing_degrees} degrees"
    )


def main() -> None:
    print(describe_observer())


if __name__ == "__main__":
    main()
