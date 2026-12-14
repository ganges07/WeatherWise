
import math
from bisect import bisect_right


EARTH_RADIUS_MILES = 3958.8


def calculate_distance(point1, point2):
    """Calculate distance between two [longitude, latitude] points."""

    lon1, lat1 = map(math.radians, point1)
    lon2, lat2 = map(math.radians, point2)

    dlon = lon2 - lon1
    dlat = lat2 - lat1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def get_route_coordinates(geometry):
    """Extract coordinates from GeoJSON LineString or MultiLineString."""

    if not geometry:
        raise ValueError("Route geometry is missing.")

    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates", [])

    if geometry_type == "LineString":
        return coordinates

    if geometry_type == "MultiLineString":
        return [
            point
            for line in coordinates
            for point in line
        ]

    raise ValueError("Unsupported route geometry type.")


def generate_checkpoints(
    geometry,
    duration_seconds,
    interval_miles=25,
    route_distance_miles=None,
):
    """
    Generate checkpoints at regular mileage intervals.
    Include the starting point and destination.
    Estimate checkpoint arrival time using route progress.
    """

    if interval_miles not in [10, 25, 50]:
        raise ValueError("Interval must be 10, 25, or 50 miles.")

    if duration_seconds is None or duration_seconds <= 0:
        raise ValueError("A valid route duration is required.")

    coordinates = get_route_coordinates(geometry)

    if len(coordinates) < 2:
        raise ValueError("Route must contain at least two coordinates.")

    cumulative_distances = [0.0]

    for index in range(1, len(coordinates)):
        segment_distance = calculate_distance(
            coordinates[index - 1],
            coordinates[index],
        )

        cumulative_distances.append(
            cumulative_distances[-1] + segment_distance
        )

    geometry_distance = cumulative_distances[-1]

    if geometry_distance <= 0:
        raise ValueError("Route distance must be greater than zero.")

    total_distance = (
        geometry_distance
        if route_distance_miles is None
        else float(route_distance_miles)
    )
    if not math.isfinite(total_distance) or total_distance <= 0:
        raise ValueError("Route distance must be greater than zero.")

    geometry_scale = total_distance / geometry_distance
    targets = []
    distance = 0.0

    while distance < total_distance:
        targets.append(distance)
        distance += interval_miles

    if not targets or targets[-1] != total_distance:
        targets.append(total_distance)

    checkpoints = []
    segment_index = 1

    for checkpoint_number, target_distance in enumerate(targets, start=1):
        geometry_target = target_distance / geometry_scale

        while (
            segment_index < len(cumulative_distances) - 1
            and cumulative_distances[segment_index] < geometry_target
        ):
            segment_index += 1

        start_distance = cumulative_distances[segment_index - 1]
        end_distance = cumulative_distances[segment_index]

        start_point = coordinates[segment_index - 1]
        end_point = coordinates[segment_index]

        segment_length = end_distance - start_distance

        if segment_length == 0:
            fraction = 0
        else:
            fraction = (
                geometry_target - start_distance
            ) / segment_length

        longitude = (
            start_point[0]
            + fraction * (end_point[0] - start_point[0])
        )

        latitude = (
            start_point[1]
            + fraction * (end_point[1] - start_point[1])
        )

        progress = target_distance / total_distance
        arrival_offset_seconds = progress * duration_seconds

        checkpoints.append({
            "checkpoint_id": checkpoint_number,
            "distance_from_start_miles": round(target_distance, 2),
            "latitude": round(latitude, 6),
            "longitude": round(longitude, 6),
            "arrival_offset_seconds": round(
                arrival_offset_seconds, 2
            ),
        })

    return checkpoints


def generate_route_segments(geometry, checkpoints):
    """Split the road geometry at checkpoint positions for risk coloring."""

    if len(checkpoints) < 2:
        raise ValueError("At least two checkpoints are required.")

    coordinates = get_route_coordinates(geometry)
    if len(coordinates) < 2:
        raise ValueError("Route must contain at least two coordinates.")

    cumulative_distances = [0.0]
    for index in range(1, len(coordinates)):
        cumulative_distances.append(
            cumulative_distances[-1]
            + calculate_distance(coordinates[index - 1], coordinates[index])
        )

    geometry_distance = cumulative_distances[-1]
    route_distance = checkpoints[-1]["distance_from_start_miles"]
    if geometry_distance <= 0 or route_distance <= 0:
        raise ValueError("Route distance must be greater than zero.")

    def point_at_distance(target):
        if target <= 0:
            return coordinates[0]
        if target >= geometry_distance:
            return coordinates[-1]

        index = max(0, bisect_right(cumulative_distances, target) - 1)
        segment_length = (
            cumulative_distances[index + 1] - cumulative_distances[index]
        )
        fraction = (
            (target - cumulative_distances[index]) / segment_length
            if segment_length > 0
            else 0
        )
        return [
            coordinates[index][0]
            + fraction * (coordinates[index + 1][0] - coordinates[index][0]),
            coordinates[index][1]
            + fraction * (coordinates[index + 1][1] - coordinates[index][1]),
        ]

    segments = []
    for index in range(1, len(checkpoints)):
        previous = checkpoints[index - 1]
        current = checkpoints[index]
        start = (
            previous["distance_from_start_miles"]
            / route_distance
            * geometry_distance
        )
        end = (
            current["distance_from_start_miles"]
            / route_distance
            * geometry_distance
        )
        segment_coordinates = [point_at_distance(start)]
        segment_coordinates.extend(
            coordinates[point_index]
            for point_index in range(1, len(coordinates) - 1)
            if start < cumulative_distances[point_index] < end
        )
        segment_coordinates.append(point_at_distance(end))
        segments.append({
            "from_checkpoint_id": previous["checkpoint_id"],
            "to_checkpoint_id": current["checkpoint_id"],
            "distance_miles": round(
                current["distance_from_start_miles"]
                - previous["distance_from_start_miles"],
                2,
            ),
            "coordinates": segment_coordinates,
        })

    return segments
