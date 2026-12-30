"""High School Story's scenes over backgrounds (reference/Other Games/docs/HSS_HU_PLAN.md H5; decision D7: a reviewed
keyword table). HSS has no backgrounds of its own: its dialogue played over the campus map. Each scene here takes the
picture of the place its words name: the first place its narration mentions, else the place its lines mention most, else
the school's quad. The time of day comes the same way (night, sunset), else day. A scene whose place is wrong gets an
entry in hss_background_overrides.json (`chain/scene` -> place or resource id).

The pictures are Choices: Stories You Play's (owner, 2026-12-01): its High School Story books' own wherever they
have the place, else its other books' (the romance style first), 1688 x 2048, a panorama's middle; the HSS add-on
carries them (ADDON_BACKGROUNDS, from the player's Choices mirror: reference/Other Games/docs/CHOICES_ENGINE.md). Only
where Choices has no such place, SHS HD's episode pictures (the Old West town, a film set) or an SHS episode's SD one (a
treehouse).

An episode built without the add-on (no art) names SHS's shared bank (ids 1000-1138, the app's own; SHS HD shows its HD
copy) for the places the bank has (BANK), and leaves the others out.
"""
import json
from pathlib import Path
import re

OVERRIDES_FILE = Path(__file__).with_name('hss_background_overrides.json')
DEFAULT_PLACE = 'quad'
# The backgrounds the add-on carries, each at ADDON_BG_BASE + its place here (only ever added to once shipped): `ch:` a
# Choices background by name (its latest version); plain, SHS HD's episode picture by its number in the 2026-11 audit's
# bg-hd/; `sd:`, an SHS episode's with no HD copy (its bg-sd/).
ADDON_BACKGROUNDS = ('ch:bgz_romance_int_plane_charter_neutral', 'ch:bgz_romance_int_gate_airport_neutral',
                     'ch:bgz_romance_int_bullpen_police_neutral', 'ch:bgz_romance_int_courtroom_austere_neutral',
                     'ch:bgz_romance_int_room_hospital_blue_day', 'ch:bgz_romance_int_room_hospital_blue_night',
                     'ch:bgz_romance_ext_graveyard_romantic_day', 'ch:bgz_romance_ext_graveyard_romantic_night',
                     'ch:bgz_romance_ext_farmhouse_fancy_day', 'ch:bgz_romance_ext_barn_old_night',
                     'ch:bgz_romance_ext_barn_old_day', 'ch:bgz_romance_int_club_comedy_neutral',
                     'ch:bgz_romance_ext_grove_tropical_day', 'ch:bgz_romance_ext_grove_tropical_night',
                     'ch:bgz_romance_int_room_living_bridal_day', 'ch:bgz_romance_int_room_living_bridal_night',
                     'ch:bgz_romance_int_boutique_gown_day', 'ch:bgz_romance_ext_cliffs_wedding_blue_day',
                     'ch:bgz_romance_ext_cliffs_wedding_blue_night', 'ch:bgz_romance_int_nightclub_bar_neutral',
                     'ch:bgz_romance_ext_castle_french_day', 'ch:bgz_romance_ext_castle_french_night',
                     'ch:bgz_romance_ext_cliff_overlook_day', 'ch:bgz_romance_ext_cliff_overlook_night', 'sd:0262',
                     'ch:bgz_romance_ext_santa_workshop_christmas_day', 'ch:bgz_romance_int_limo_fancy_neutral',
                     'ch:bgz_romance_int_cabin_cozy_day', 'ch:bgz_romance_int_cabin_cozy_night',
                     'ch:bg_romance_ext_jungle_trail_day', 'ch:bgz_romance_ext_jungle_trail_night',
                     'ch:bgz_romance_ext_zoo_habitat_day', 'ch:bgz_romance_ext_zoo_habitat_night',
                     'ch:bgz_romance_ext_maze_hedge_day', 'ch:bgz_romance_ext_maze_hedge_night',
                     'ch:bgz_romance_ext_beach_boardwalk_day', 'ch:bgz_romance_ext_beach_boardwalk_night',
                     'ch:bgz_romance_int_diner_50s_day', 'ch:bgz_romance_int_diner_50s_night',
                     'ch:bgz_romance_ext_frat_backyard_pool_day', 'ch:bgz_romance_ext_frat_backyard_pool_night',
                     'ch:bgz_romance_int_house_opera_neutral', 'ch:bgz_romance_int_pool_indoor_day',
                     'ch:bgz_romance_int_pool_indoor_night', '0004', 'ch:bgz_romance_int_saloon_western_neutral',
                     'ch:bgz_romance_ext_paddock_horses_day', 'ch:bgz_romance_ext_paddock_horses_night',
                     'ch:bgz_romance_ext_vineyard_italian_day', 'ch:bgz_romance_ext_vineyard_greek_night',
                     'ch:bgz_romance_int_classroom_science_day', 'ch:bg_romance_int_concourse_galleria_mall_day',
                     'ch:bgz_romance_ext_marina_coastal_day', 'ch:bgz_romance_ext_marina_coastal_night',
                     'ch:bgz_romance_ext_deck_yacht_day', 'ch:bgz_romance_ext_deck_yacht_night',
                     'ch:bgz_romance_int_office_corner_corporation_day',
                     'ch:bgz_romance_int_office_corner_corporation_night', 'ch:bgz_romance_ext_train_station_day',
                     'ch:bgz_romance_ext_train_station_night', 'ch:bgz_romance_int_suite_dc_day',
                     'ch:bgz_romance_int_suite_dc_night', 'ch:bg_romance_int_hotel_lobby_neutral',
                     'ch:bgz_romance_ext_forest_rocky_day', 'ch:bgz_romance_ext_forest_rocky_night',
                     'ch:bgz_romance_ext_resort_snow_day', 'ch:bgz_romance_ext_resort_snow_night',
                     'ch:bgz_romance_ext_cave_entrance_day', 'ch:bgz_romance_ext_cave_entrance_night',
                     'ch:bgz_romance_ext_estate_grand_day', 'ch:bgz_romance_ext_estate_grand_night',
                     'ch:bgz_romance_int_gala_formal_neutral', 'ch:bgz_romance_int_bakery_cozy_day',
                     'ch:bgz_romance_int_bakery_cozy_night', 'ch:bgz_romance_int_shop_flower_neutral',
                     'ch:bgz_romance_int_store_animal_stuffed_neutral', 'ch:bgz_romance_int_foyer_gallery_neutral',
                     'ch:bgz_romance_int_room_backstage_neutral', '0125',
                     'ch:bg_romance_int_dorm_main_holiday_night', 'ch:bgz_romance_ext_dorm_rooftop_day',
                     'ch:bg_romance_ext_dorm_rooftop_night', 'ch:bgz_romance_ext_garden_flowers_day',
                     'ch:bgz_romance_ext_garden_flowers_night', 'ch:bgz_romance_ext_golf_course_generic_day',
                     'ch:bgz_romance_ext_golf_course_night', 'ch:bgz_romance_ext_carnival_school_day',
                     'ch:bgz_romance_ext_carnival_school_night', 'ch:bgz_romance_ext_house_haunted_night',
                     'ch:bgz_romance_ext_quad_college_day', 'ch:bgz_romance_ext_quad_college_night',
                     'ch:bgz_romance_int_cell_prison_neutral', 'ch:bgz_romance_int_aquarium_fancy_neutral',
                     'ch:bgz_romance_int_lockup_security_neutral', 'ch:bgz_reg_modern_int_room_locker_neutral',
                     'ch:bgz_romance_int_school_hallway_neutral', 'ch:bgz_romance_int_school_cafeteria_day',
                     'ch:bgz_romance_int_classroom_humanities_day', 'ch:bgz_romance_int_campus_library_day',
                     'ch:bgz_reg_modern_int_gym_school_day', 'ch:bg_reg_modern_int_gym_school_night',
                     'ch:bgz_romance_ext_field_football_highschool_day',
                     'ch:bg_romance_ext_field_football_highschool_night',
                     'ch:bg_romance_ext_field_football_highschool_day',
                     'ch:bgz_romance_int_school_auditorium_podium_generic_neutral',
                     'ch:bgz_romance_int_classroom_band_day', 'ch:bgz_romance_int_classroom_band_night',
                     'ch:bgz_romance_int_office_generic_neutral', 'ch:bgz_romance_int_office_nurse_school_neutral',
                     'ch:bgz_romance_int_gym_workout_tigers_day', 'ch:bgz_romance_int_gym_workout_tigers_night',
                     'ch:bg_romance_ext_school_courtyard_day', 'ch:bgz_romance_ext_campus_quad_night',
                     'ch:bgz_romance_ext_campus_modern_day', 'ch:bg_romance_ext_campus_modern_night',
                     'ch:bgz_romance_ext_lot_parking_day', 'ch:bgz_romance_ext_lot_parking_night',
                     'ch:bgz_romance_int_gym_homecoming_night', 'ch:bgz_romance_int_house_party_generic_neutral',
                     'ch:bg_romance_int_party_ambience_night',
                     'ch:bgz_romance_int_restaurant_upscale_neutral', 'ch:bg_romance_int_restaurant_upscale_night',
                     'ch:bgz_romance_int_restaurant_pizza_generic_neutral', 'ch:bgz_romance_int_coffee_shop_day',
                     'ch:bgz_romance_int_coffee_shop_night', 'ch:bgz_romance_int_theater_movie_neutral',
                     'ch:bgz_flat_int_store_convenience_modern_clean_neutral', 'ch:bg_romance_ext_beach_island_day',
                     'ch:bgz_romance_ext_beach_island_night', 'ch:bgz_romance_ext_campus_park_day',
                     'ch:bgz_romance_ext_campus_park_night', 'ch:bgz_romance_ext_docks_lake_day',
                     'ch:bgz_romance_ext_docks_lake_night', 'ch:bgz_flat_ext_park_skate_ramps_graffiti_day',
                     'ch:bg_romance_ext_downtown_sf_day', 'ch:bgz_romance_ext_downtown_sf_night',
                     'ch:bg_romance_ext_town_center_day', 'ch:bg_romance_ext_town_center_night',
                     'ch:bg_romance_int_car_highway_day', 'ch:bg_romance_int_car_parked_night',
                     'ch:bgz_romance_int_dorm_bedroom_day', 'ch:bgz_romance_int_dorm_bedroom_night',
                     'ch:bgz_romance_ext_house_suburban_day', 'ch:bgz_romance_ext_house_suburban_night',
                     'ch:bgz_romance_ext_backyard_shed_day', 'ch:bgz_romance_ext_backyard_shed_night',
                     'ch:bgz_romance_int_kitchen_country_day', 'ch:bgz_romance_int_kitchen_country_night',
                     'ch:bg_half_modern_int_gameroom_hotel_neutral', 'ch:bg_romance_int_roller_arcade_night',
                     'ch:bgz_romance_ext_garage_auto_day', 'ch:bgz_romance_ext_garage_auto_night',
                     'ch:bgz_romance_int_bus_school_day', 'ch:bgz_romance_int_bathroom_neutral',
                     # revision 5 (2026-12-03): Hearst High, as Choices' HSS books show it (its front reads "Hearst High
                     # School"; its halls are green, the school's colour); your school stays Berry High's pictures
                     'ch:bg_romance_ext_campus_retro_day', 'ch:bg_romance_ext_campus_retro_night',
                     'ch:bgz_romance_int_school_hallway_green_neutral',
                     # revision 6 (main-story staging, batch 1): the empty lot the school starts on (HSS's opening map)
                     'ch:bgz_romance_ext_field_grassy_green_day',
                     # (Hearst High's football field: no Berry signage)
                     'ch:bgz_romance_ext_field_football_school_generic_day', 'ch:bgz_romance_ext_school_field_night',
                     'ch:bgz_romance_int_arena_robot_neutral', 'ch:bgz_romance_int_lab_computer_neutral',
                     'ch:bgz_romance_ext_campsite_solo_day', 'ch:bgz_romance_ext_campsite_mountain_night',
                     'ch:bgz_romance_ext_alley_school_day', 'ch:bgz_romance_ext_fancy_garden_stage_night',
                     'ch:bgz_romance_int_backstage_theatre_neutral',
                     # revision 8 (main-story staging, batch 2): the science fair, the art room, the prep dorm's
                     # stables, Wes's trailer park, B.A.N.G.'s alien hive, Athena Academy's Grand Hall, the pro football
                     # game, the cheer retreat and Payton's living room
                     'ch:bgz_romance_int_academy_bernhardt_sciencefair_neutral', 'ch:bgz_romance_int_classroom_art_neutral',
                     'ch:bg_romance_int_stables_fancy_day', 'ch:bg_crime_ext_trailerpark_entrance_night',
                     'ch:bgz_romance_ext_planet_tough_day', 'ch:bgz_reg_modern_int_hall_grand_neutral',
                     'ch:bg_ill_ext_stadium_gfu_gameday_day', 'ch:bg_romance_int_dance_studio_neutral',
                     'ch:bg_romance_int_home_living_room_warm_day',
                     # revision 9 (owner's play of the detours): Julian's car parked on a small-town street (the cake
                     # stop) and a school auto shop's garage bays (Nishan's workshop)
                     'ch:bgz_romance_int_car_lake_town_day', 'ch:bgz_layered_romance_garage_mechanical_neutral',
                     # revision 10 (batch 2's side stories as detours): Mia's beach house (its living room by day and
                     # by night, the beach bonfire at sunset and at night, a bedroom), and Paris (first class, the city
                     # from above, the Champs-Elysees, a jeweller, the shoe shop, a perfumery, the Louvre, the Seine,
                     # lunch by the Eiffel Tower, backstage, Brigette's flat, the tower, the catwalk)
                     'ch:bgz_romance_int_house_beach_day', 'ch:bgz_romance_ext_beach_bonfire_day',
                     'ch:bgz_romance_ext_beach_bonfire_night', 'ch:bgz_romance_int_house_beach_party_night',
                     'ch:bgz_romance_int_bedroom_beach_night', 'ch:bgz_romance_int_plane_firstclass_seats_neutral',
                     'ch:bgz_romance_ext_paris_aerial_day', 'ch:bgz_romance_ext_shopping_paris_day',
                     'ch:bgz_romance_int_store_jewelry_neutral', 'ch:bgz_romance_int_boutique_upscale_closet_neutral',
                     'ch:bgz_romance_int_boutique_cosmetic_neutral', 'ch:bgz_romance_int_museum_louvre_neutral',
                     'ch:bgz_romance_ext_street_paris_day', 'ch:bg_romance_int_restaurant_parisian_day',
                     'ch:bgz_romance_int_backstage_fashion_neutral', 'ch:bgz_romance_int_apartment_paris_day',
                     'ch:bgz_romance_ext_balcony_paris_eiffel_day', 'ch:bgz_romance_int_catwalk_fashion_neutral',
                     # revision 11 (the School Play's slumber party detour): Autumn's bedroom at night, an artist's room
                     'ch:bgz_romance_int_bedroom_cozy_night',
                     # revision 12 (main-story staging, batch 3): Athena's soccer pitch, the woodworking shop, the tea
                     # shop, the fashion magazine's office and photo set
                     'ch:bgz_romance_ext_field_soccer_day', 'ch:bgz_romance_int_store_woodshop_carvings_neutral',
                     'ch:bgz_romance_int_room_tea_fancy_neutral', 'ch:bgz_romance_int_office_fashion_neutral',
                     'ch:bgz_romance_int_set_photoshoot_neutral',
                     # (batch 3, ch. 22-24): the hurricane town, the house frame, the country club outside, its main
                     # room and its tea room
                     'ch:bgz_romance_ext_neighborhood_quaint_day', 'ch:bgz_romance_ext_barn_field_unfinished_day',
                     'ch:bgz_romance_ext_club_country_fancy_day', 'ch:bgz_romance_int_ballroom_club_country_day',
                     'ch:bgz_romance_int_dinette_classy_tea_day',
                     # (batch 3, ch. 25-28): Greece (the coast, the hotel room, a village lane, the ruins, the oracle's
                     # temple, the seaside restaurant, the theater, the stone maze), the courthouse front and hallway,
                     # the prison visiting room
                     'ch:bgz_romance_ext_greece_wide_day', 'ch:bgz_romance_int_bedroom_greek_neutral',
                     'ch:bgz_romance_ext_village_greek_day', 'ch:bg_romance_ext_acropolis_ruins_day',
                     'ch:bgz_historical_int_temple_greek_neutral', 'ch:bgz_romance_ext_restaurant_pier_night',
                     'ch:bgz_romance_int_theater_curtains_night', 'ch:bgz_romance_ext_labryinth_maze_path_neutral',
                     'ch:bgz_romance_ext_entrance_courthouse_intimidating_day',
                     'ch:bgz_romance_int_hallway_courthouse_neutral', 'ch:bgz_romance_int_room_visitation_neutral',
                     # revision 13 (Truth or Dare, the side story Payton invites you to in The Showdown): her backyard
                     # pool party and her marble bathroom
                     'ch:bgz_romance_ext_backyard_pool_night', 'ch:bgz_romance_int_bathroom_fancy_neutral',
                     # revision 14 (main-story staging, batch 4): Ezra's benefit concert, the cheer camp's lodge, the
                     # pre-finals press conference, the stadium tunnel, the school cafeteria's kitchen and Sakura's
                     # gaming bedroom; and for batch 3's pass scenes (Greek Holiday's Thermopylae springs, Delphi's
                     # theatre now that the Acropolis is the Parthenon's)
                     'ch:bgz_romance_ext_amphitheatre_concert_venue_night', 'ch:bg_ill_ext_campground_forest_lodge_day',
                     'ch:bg_crime_int_pressroom_cameras_neutral', 'ch:bg_ill_int_stadium_tunnel_night',
                     'ch:bgz_romance_int_kitchen_restaurant_industrial_neutral',
                     'ch:bgz_ill_int_bedroom_streaming_camera_moody_neutral', 'ch:bgz_romance_ext_temple_oasis_greek_day',
                     'ch:bgz_romance_ext_amphitheatre_roman_day',
                     # revision 15 (main-story staging, batch 5): the boutique, the hotel gym at night, the stadium
                     # tunnel by day, the Quiz Bowl's lobby, the junkyard, the pawn shop, the safe house and the salon
                     'ch:bgz_crime_int_shop_fashion_neutral', 'ch:bgz_ill_int_gym_indoor_fancy_night',
                     'ch:bg_ill_int_stadium_tunnel_day', 'ch:bg_ill_int_lobby_banners_neutral',
                     'ch:bgz_romance_ext_junkyard_cars_old_day', 'ch:bgz_romance_int_store_pawn_neutral',
                     'ch:bgz_romance_int_livingroom_safe_grundgy_dark_neutral', 'ch:bgz_flat_int_salon_city_fancy_day',
                     # revision 16 (batch 6): the Cascadia train (its lounge car, a compartment, the baggage car and
                     # the boiler room), the old town's streets and the gothic campus courtyard
                     'ch:bgz_romance_int_hallway_train_neutral', 'ch:bgz_romance_int_countryside_train_day',
                     'ch:bgz_romance_int_backstage_storage_props_costumes_neutral',
                     'ch:bgz_historical_int_room_boiler_neutral', 'ch:bgz_historical_ext_streets_renaissance_day',
                     'ch:bgz_romance_ext_garden_courtyard_campus_gothic_day',
                     # revision 17 (batch 7): HeroCon (the floor, the stage, the food court), the scavenger hunt's
                     # town square, gazebo park, drive-in, night bus and ice cream shop, the dance's photo booth, the
                     # council's meeting room; Washington (a museum, the Mall, a columned memorial, the library, the
                     # statue hall, the portrait parlor, a hidden study), the Young Leaders' lecture hall and lounge
                     'ch:bgz_romance_int_convention_floor_day',
                     'ch:bgz_romance_int_convention_stage_modern_spotlights_neutral',
                     'ch:bgz_romance_int_hall_food_court_booths_tables_neutral', 'ch:bgz_romance_ext_town_fountain_generic_day',
                     'ch:bgz_romance_ext_park_gazebo_garden_day', 'ch:bgz_romance_ext_theater_drivein_night',
                     'ch:bgz_romance_int_bus_orange_city_night', 'ch:bgz_romance_int_shop_icecream_day',
                     'ch:bgz_romance_int_booth_photo_generic_neutral', 'ch:bgz_romance_int_conference_small_basic_neutral',
                     'ch:bgz_romance_int_museum_historical_neutral', 'ch:bg_romance_ext_campus_park_spring_day',
                     'ch:bgz_romance_ext_temple_ceres_day', 'ch:bgz_romance_int_congress_library_day',
                     'ch:bgz_romance_int_museum_historical_statues_day', 'ch:bgz_romance_int_parlor_gallery_day',
                     'ch:bgz_historical_int_study_hidden_day', 'ch:bg_romance_int_lecture_hall_neutral',
                     'ch:bgz_romance_int_hotel_table_lounge_neutral',
                     # revision 18 (batch 8): the empty lot and the community garden, the parade floats' warehouse and
                     # the parade setup downtown, Spicy Boyz's booths, the frat house and its party, Burger Baron's
                     # front, the alley, the abandoned lot, the dumping grounds and the graveyard at night
                     'ch:bgz_romance_ext_lot_empty_dirt_day', 'ch:bgz_romance_ext_lot_empty_garden_day',
                     'ch:bgz_horror_int_warehouse_mardigras_neutral', 'ch:bgz_romance_ext_city_parking_lot_parade_setup_day',
                     'ch:bg_ill_int_diner_booth_day', 'ch:bgz_romance_ext_frat_house_woods_day',
                     'ch:bgz_romance_int_livingroom_frat_party_neutral', 'ch:bgz_romance_ext_restaurant_street_generic_night',
                     'ch:bgz_romance_ext_alleyway_city_night', 'ch:bg_flat_ext_lot_abandoned_night',
                     'ch:bgz_romance_ext_grounds_dumping_night', 'ch:bgz_romance_ext_graveyard_foggy_night',
                     # revision 19 (batch 9): Razor's warehouse and its fire, the industrial park at night, Sakura's
                     # garage; Foxtail River by day and night, Fort Smash's cabin outside (day, night) and in
                     'ch:bg_romance_int_warehouse_grimy_neutral', 'ch:bg_romance_int_warehouse_grimy_fire_neutral',
                     'ch:bgz_romance_ext_factory_abandoned_night', 'ch:bgz_romance_int_garage_tools_neutral',
                     'ch:bgz_romance_ext_stream_purified_day', 'ch:bgz_romance_ext_stream_purified_night',
                     'ch:bgz_romance_ext_cabin_spooky_day', 'ch:bgz_romance_ext_cabin_spooky_night',
                     'ch:bgz_romance_int_cabin_wooden_neutral',
                     # revision 20 (batch 10): Davenport Saddlery's tack room, Preston's Paris campus path, the Book
                     # Nook and Hearst's TV studio
                     'ch:bgz_romance_int_storage_saddles_neutral', 'ch:bg_romance_ext_path_campus_walkway_day',
                     'ch:bg_flat_int_bookshop_quaint_day', 'ch:bgz_romance_int_room_television_studio_news_cameras_neutral',
                     # revision 21 (batch 11): Max's gym and the outdoor dance floor of The Final Tally's party
                     'ch:bgz_romance_int_gym_workout_generic_neutral', 'ch:bg_romance_ext_campus_quad_dance_night',
                     # revision 23 (side batch S1; 22 was the lists by kind): Gabriela's school hallway and living room
                     # (Girls Who Code); Hope's Story's bowling alley, the alley behind the studio, Hope's bedroom, the
                     # rainy search downtown, the stormy beach, the drive in the rain and the Cybersmile office
                     'ch:bgz_horror_int_hallway_school_neutral', 'ch:bgz_ill_int_livingroom_home_cozy_simple_night',
                     'ch:bgz_romance_int_bowling_retro_neutral', 'ch:bgz_romance_ext_alleyway_city_day',
                     'ch:bgz_romance_int_bedroom_teen_day', 'ch:bgz_romance_ext_downtown_studio_rainy_day',
                     'ch:bgz_romance_ext_ocean_shore_storm', 'ch:bgz_ill_int_car_generic_rain_night',
                     'ch:bg_ill_int_office_cubicles_modern_neutral',
                     # revision 24 (side batch S2): Ezra's band series (the underground bar, the neon ballroom, the
                     # desert and California festivals, backstage, the venues and stages, the recording studio, the album
                     # party) and Home Field's baseball diamond
                     'ch:bg_romance_int_bar_live_music_underground_moody_night', 'ch:bgz_ill_int_ballroom_stage_neon_neutral',
                     'ch:bgz_romance_ext_desert_festival_day', 'ch:bgz_romance_ext_festival_music_california_sunset_day',
                     'ch:bgz_romance_ext_field_baseball_day', 'ch:bgz_romance_int_backstage_venue_musical_neutral',
                     'ch:bgz_romance_int_concert_venue_neutral', 'ch:bgz_romance_int_stage_musical_crowded_neutral',
                     'ch:bgz_romance_int_studio_recording_neutral', 'ch:bgz_romance_int_venue_concert_vibrant_neutral',
                     'ch:bgz_romance_int_venue_party_album_neutral',
                     # revision 25 (side batches S3-S4): the film studio lot, the hostage set and the premiere (Lights,
                     # Camera, Action), the hospital hall and waiting room (V is for Victory, Mia's Story), the thrift
                     # store and the go-kart track (Kimi's stories); the election arc's Kepler front, council chamber,
                     # City Hall staircase, museum gala steps and awards banquet
                     'ch:bgz_romance_ext_studio_lot_day', 'ch:bgz_historical_int_building_abandoned_neutral',
                     'ch:bgz_romance_ext_premiere_carpet_red_night', 'ch:bgz_romance_int_hallway_hospital_generic_neutral',
                     'ch:bg_romance_int_hospital_waiting_night',
                     'ch:bgz_stylized_int_shop_thrift_clothes_trinkets_rustic_neutral',
                     'ch:bgz_romance_int_track_kart_go_neutral', 'ch:bgz_romance_ext_office_modern_day',
                     'ch:bgz_romance_int_conference_circular_luxurious_neutral', 'ch:bg_romance_int_staircase_grand_neutral',
                     'ch:bgz_romance_ext_gala_museum_day', 'ch:bg_ill_int_ballroom_stage_tables_fancy_night',
                     # revision 26 (side batches S5-S6): Wings Atomica (the blog series, and ch. 86 now too) and the
                     # Rebel Hangout's loft; La Gallina Galleta's tower, Statton's front, the nail salon and pet store
                     # (Retail Therapy); the backyard wedding, Charlotte's office, Twin Branches, the farmer's market
                     # and the petting zoo
                     'ch:bgz_flat_int_diner_town_generic_day', 'ch:bgz_romance_int_loft_garage_posters_day',
                     'ch:bgz_romance_ext_tower_city_day', 'ch:bgz_romance_ext_school_elite_day',
                     'ch:bgz_romance_int_salon_nail_neutral', 'ch:bgz_romance_int_store_pet_day',
                     'ch:bgz_romance_ext_backyard_wedding_simple_day',
                     'ch:bgz_ill_int_study_work_desk_table_modern_neutral', 'ch:bgz_romance_ext_school_rural_day',
                     'ch:bgz_romance_ext_market_farmers_day', 'ch:bgz_romance_ext_zoo_petting_day',
                     # revision 27 (the named dates): the boardwalk's mirror maze and Ferris wheel, Lake Plynt, the
                     # steampunk faire, the quinceanera ballroom, the Mexican restaurant, the museum opening, the radio
                     # station roof, the country club at night, the pool hall, mini golf, the VR world's armory, plains,
                     # mountain castle and waterfall, the rapids and glowing cave, the hockey arena, Barcelona's
                     # cathedrals, the stargazing meadow, the Derby racetrack and the orchard
                     'ch:bgz_romance_int_mirror_maze_carnival', 'ch:bgz_romance_ext_wheel_ferris_view_day',
                     'ch:bgz_romance_ext_wheel_ferris_view_night', 'ch:bgz_romance_ext_beach_lake_day',
                     'ch:bgz_romance_ext_lake_cove_hidden_waterfall_day', 'ch:bgz_romance_ext_fair_town_square_day',
                     'ch:bg_romance_int_hotel_ballroom_neutral_wedding', 'ch:bgz_romance_int_restaurant_mexican_neutral',
                     'ch:bgz_romance_int_gala_museum_neutral', 'ch:bg_romance_ext_rooftop_city_day',
                     'ch:bgz_romance_ext_club_country_fancy_night', 'ch:bgz_romance_int_billiards_room_neutral',
                     'ch:bgz_romance_ext_park_theme_golf_day', 'ch:bgz_romance_int_armory_sword_bows_neutral',
                     'ch:bg_fantasy_ext_grasslands_empty_day', 'ch:bg_fantasy_ext_mountains_castle_day',
                     'ch:bgz_romance_ext_waterfall_beautiful_night', 'ch:bgz_romance_ext_rafting_rapids_day',
                     'ch:bgz_romance_int_cave_bioluminescent_neutral', 'ch:bgz_romance_ext_stadium_hockey_day',
                     'ch:bgz_romance_int_tunnel_rink_neutral', 'ch:bgz_romance_int_rink_hockey_neutral',
                     'ch:bgz_romance_int_cathedral_colorful_day', 'ch:bgz_romance_ext_cathedral_royal_day',
                     'ch:bgz_romance_ext_meadow_beautiful_night', 'ch:bg_romance_ext_racetrack_grassy_day',
                     'ch:bgz_romance_ext_castle_orchard_night',
                     # revision 28 (the guest stories): Monster High's clock tower, gothic castle and hallway, the
                     # Halloween carnival and its prize tents, the Born This Way art studio, Santa's Christmas homes,
                     # winter streets, snowy sky, aurora and workshop, the kids' art class, the theme park and candy
                     # shop, the storage closet, the theater front, stage and pageant greenroom, the night
                     # construction site, the tailor's, the modern fireplace, the podcast studio, the playground and
                     # Calvin's living room
                     'ch:bgz_romance_int_tower_clock_night', 'ch:bgz_horror_ext_castle_gothic_night',
                     'ch:bgz_romance_int_hallway_school_campus_gothic_day', 'ch:bgz_romance_ext_festival_halloween_night',
                     'ch:bgz_historical_ext_tents_carnival_night', 'ch:bg_ill_int_penthouse_art_studio_day',
                     'ch:bgz_romance_int_bedroom_cozy_christmas_neutral', 'ch:bgz_romance_ext_house_suburban_winter_night',
                     'ch:bgz_romance_int_apartment_livingroom_christmas_neutral',
                     'ch:bgz_romance_ext_neighborhood_suburban_winter_night', 'ch:bgz_romance_ext_sky_starry_snowy_night',
                     'ch:bgz_romance_ext_landscape_snow_aurora_night', 'ch:bg_fantasy_int_workshop_steampunk_neutral',
                     'ch:bgz_romance_int_classroom_kids_elementary_paints_neutral', 'ch:bgz_romance_ext_park_theme_extreme_day',
                     'ch:bgz_romance_int_shop_candy_neutral', 'ch:bgz_romance_int_closet_storage_boxes_neutral',
                     'ch:bgz_romance_ext_theater_front_city_night', 'ch:bgz_romance_int_theater_night',
                     'ch:bgz_romance_int_greenroom_backstage_mirrors_pageant_neutral',
                     'ch:bgz_romance_ext_construction_site_night', 'ch:bgz_romance_int_shop_tailor_neutral',
                     'ch:bgz_romance_int_fireplace_modern_neutral', 'ch:bg_ill_int_podcast_studio_neutral',
                     'ch:bgz_romance_ext_playground_metal_day', 'ch:bg_ill_int_livingroom_modern_cozy_day',
                     # revision 29 (the story premiums): the dojo, Hollywood and its pool, the sorority house, New
                     # York's park, streets, subway and bridge, the server room, the dumpsters, Magic Funland and
                     # its pirate ride, the observatory and planetarium, the fan fictions' and fairy tale's worlds,
                     # the spa, the ropes course, the circus, the ballpark, the highway and the fireworks balcony
                     'ch:bgz_romance_int_dojo_simple_neutral', 'ch:bgz_romance_int_servers_generic_neutral',
                     'ch:bgz_romance_ext_house_sorority_night', 'ch:bgz_romance_ext_sign_hollywood_day',
                     'ch:bgz_romance_ext_pool_hollywood_night', 'ch:bgz_romance_ext_park_central_nyc_day',
                     'ch:bgz_romance_ext_nyc_streets_night', 'ch:bgz_romance_ext_park_theme_castle_day',
                     'ch:bgz_romance_int_hallway_haunted_neutral', 'ch:bgz_fantasy_ext_city_port_medieval_night',
                     'ch:bg_int_pirate_tunnel_dark', 'ch:bgz_historical_int_tavern_pirate_neutral',
                     'ch:bg_int_pirate_tunnel_chamber', 'ch:bgz_romance_ext_park_theme_colorful_night',
                     'ch:bgz_romance_ext_sunset_cliffs_day', 'ch:bgz_romance_ext_dumpster_back_day',
                     'ch:bgz_romance_ext_field_baseball_night', 'ch:bgz_historical_int_tent_circus_vintage_neutral',
                     'ch:bgz_romance_ext_road_montana_night', 'ch:bgz_romance_ext_observatory_griffith_night',
                     'ch:bgz_romance_ext_castle_ice_day', 'ch:bg_fantasy_ext_volcano_rim_day',
                     'ch:bg_ill_int_spa_relaxation_lounge_day', 'ch:bgz_ill_ext_title_house_historical_city_sunset',
                     'ch:bgz_romance_int_station_subway_neutral', 'ch:bgz_romance_ext_bridge_harbor_night',
                     'ch:bgz_romance_ext_course_ropes_day', 'ch:bgz_romance_ext_balcony_city_fireworks_night',
                     'ch:bg_fantasy_int_airship_bridge_day', 'ch:bgz_romance_ext_space_ship_night',
                     'ch:bgz_half_historical_int_kitchen_castle', 'ch:bgz_romance_ext_sky_clouds_high_day',
                     'ch:bgz_historical_int_tower_romantic_night', 'ch:bgz_historical_int_ballroom_beautiful_night',
                     'ch:bgz_romance_int_planetarium_romantic_neutral',
                     # revision 30 (the holidays): winter campus, streets, parks, lake, forest and slopes, the ski
                     # lodge and hot tubs, the masquerade, the sushi bar, the desert campground, the orchard and
                     # hayloft, the medieval feast, throne room and potions lab, skydiving, Valentine's venues,
                     # the spring break bus and pirate cruise, the water park, the outdoor movie and the forge
                     'ch:bgz_romance_ext_lot_parking_winter_day', 'ch:bgz_romance_ext_desert_camping_night',
                     'ch:bgz_romance_ext_desert_camping_day', 'ch:bgz_historical_int_room_dining_fancy_day',
                     'ch:bgz_historical_int_chamber_throne_night', 'ch:bgz_historical_int_lab_wizard_neutral',
                     'ch:bg_romance_ext_orchard_apple_day', 'ch:bgz_historical_int_hayloft_romantic_night',
                     'ch:bg_romance_ext_town_center_winter_day', 'ch:bgz_romance_ext_campus_modern_winter_day',
                     'ch:bgz_romance_ext_campus_park_winter_day', 'ch:bgz_romance_ext_park_carriage_winter_day',
                     'ch:bgz_romance_int_restaurant_sushi_neutral', 'ch:bgz_romance_int_ballroom_masquerade_neutral',
                     'ch:bgz_ill_int_balcony_ballroom_fancy_city_night',
                     'ch:bgz_romance_int_lobby_skydiving_training_neutral', 'ch:bgz_romance_ext_sky_clouds_high_night',
                     'ch:bgz_romance_int_bedroom_teen_winter_day', 'ch:bgz_romance_ext_house_suburban_winter_day',
                     'ch:bgz_romance_ext_lake_frozen_day', 'ch:bgz_romance_ext_forest_snow_generic_day',
                     'ch:bgz_romance_int_trailer_bedroom_modest_night',
                     'ch:bgz_romance_ext_school_courtyard_winter_day', 'ch:bgz_romance_ext_mountains_snow_hill_day',
                     'ch:bg_timeline_romance_ext_balloon_air_day', 'ch:bgz_romance_ext_coral_reef_day',
                     'ch:bgz_romance_ext_canal_romantic_day', 'ch:bgz_romance_ext_hottub_forest_night',
                     'ch:bgz_romance_ext_lodge_ski_day', 'ch:bgz_romance_int_winter_clothing_store_neutral',
                     'ch:bgz_romance_ext_lift_ski_snowy_day', 'ch:bgz_romance_int_lodge_ski_neutral',
                     'ch:bg_romance_ext_hottub_snowy_day', 'ch:bgz_romance_int_bus_charter_luxury_day',
                     'ch:bgz_romance_ext_ornate_pirate_ship_day', 'ch:bgz_romance_ext_hotel_pool_day',
                     'ch:bgz_romance_ext_movie_lawn_sunset_night', 'ch:bgz_romance_ext_festival_fall_day',
                     'ch:bgz_historical_int_blacksmith_pirate_neutral',
                     # revision 31 (owner, 2026-12-05): the real Lincoln Memorial, at night, for ch. 67
                     'ch:bgz_romance_ext_memorial_lincoln_night',
                     # revision 32 (from Choices' new pictures, 2026-12-05): Jackie's Pool Hall, a neon-lit dive
                     # (date_0013_town), and Cinderella's hearth at night (premium_0087_happily)
                     'ch:bg_ill_int_bar_blue_roan_pool_table_night', 'ch:bg_ill_int_castle_kitchen_hearth_night',
                     # revision 33 (the clique stories): the desert race track, an attic, a nightclub's entrance, a
                     # school gym dance, a greenhouse, paddocks and a rodeo arena, an ice-cream truck, a family
                     # restaurant, a music festival and its stage, an animal shelter, a boxing gym, a climbing wall,
                     # a cliff and a peak, surfing, a lighthouse
                     'ch:bg_ill_ext_track_race_abudhabi_day',
                     'ch:bg_ill_int_attic_house_old_day',
                     'ch:bgz_romance_ext_nightclub_entrance_valet_night',
                     'ch:bgz_reg_modern_int_gym_school_rave_night',
                     'ch:bgz_romance_int_greenhouse_cozy_day',
                     'ch:bgz_romance_ext_training_paddock_day',
                     'ch:bgz_romance_ext_pasture_paddock_day',
                     'ch:bgz_romance_ext_arena_rodeo_day',
                     'ch:bgz_romance_ext_food_truck_icecream_day',
                     'ch:bgz_romance_int_food_truck_icecream_neutral',
                     'ch:bgz_romance_int_restaurant_family_neutral',
                     'ch:bg_romance_ext_festival_music_day',
                     'ch:bgz_romance_ext_stage_festival_bright_night',
                     'ch:bgz_romance_int_shelter_animal_neutral',
                     'ch:bgz_romance_int_gym_boxing_day',
                     'ch:bgz_romance_int_wall_climbing_neutral',
                     'ch:bgz_romance_ext_rockcliff_high_green_day',
                     'ch:bgz_romance_ext_pine_peak_day',
                     'ch:bgz_romance_ext_ocean_surfboard_day',
                     'ch:bgz_romance_ext_lighthouse_florida_day',
                     # revision 40 (the owner's playtest notes, 2026-12-08): an artist's home (The Art of Love), shops at
                     # night (More Than Friends), a safari Jeep and a general store (Zoo for Two), a hotel elevator (You're
                     # All That), a clothing store and a football field by day and night (Breaking Routine), a school
                     # kitchen (Valentine's Day), an office hallway (Hope's Story), a high-rise restaurant (Love and the City)
                     'ch:bgz_romance_int_apartment_artist_neutral',
                     'ch:bgz_romance_ext_downtown_shops_night',
                     'ch:bgz_romance_int_dashboard_safari_day',
                     'ch:bgz_romance_int_store_general_rustic_neutral',
                     'ch:bgz_ill_int_elevator_executive_fancy_neutral',
                     'ch:bgz_romance_int_shop_clothing_neutral',
                     'ch:bgz_romance_ext_football_field_day',
                     'ch:bgz_romance_ext_football_field_night',
                     'ch:bgz_romance_int_kitchen_professional_bakery_empty_neutral',
                     'ch:bg_ill_int_hallway_business_doors_fancy_neutral',
                     'ch:bgz_romance_int_restaurant_highrise_day',
                     # revision 42 (Choices' pictures since 2026-12-05; owner, 2026-12-30): a tabletop game (The Friend
                     # Test), castle halls (Nishan's Fanfiction, Happily Ever After, Love Games), a pickup's cab, Hannah's
                     # ranch house by day and night, a janitor's closet (A Monster High Halloween), a dance battle's crowd
                     # (In Step), a jazz club (All That Jazz), a cheer arena (Here to Cheer), the Warrens' pool (The Bad
                     # Boy), a hospital's entrance (Mia's Story), a car on a city street (Missing in Action)
                     'ch:bg_ill_int_penthouse_game_room_night',
                     'ch:bg_ill_int_castle_great_hall_thrones_night',
                     'ch:bg_ill_int_castle_great_hall_ball_dressed_night',
                     'ch:bg_ill_int_castle_corridor_stone_arched_day',
                     'ch:bg_ill_int_vehicle_truck_cruz_day',
                     'ch:bg_ill_ext_ranch_harlan_yard_day',
                     'ch:bg_ill_ext_ranch_harlan_yard_night',
                     'ch:bg_ill_int_closet_storage_utility_neutral',
                     'ch:bg_ill_int_warehouse_party_shipyard_night',
                     'ch:bg_ill_int_club_velvet_doll_house_neutral',
                     'ch:bg_ill_int_arena_nationals_floor_day',
                     'ch:bg_romance_ext_pool_zeta_house_day',
                     'ch:bg_ill_ext_hospital_entrance_night',
                     'ch:bg_ill_int_car_sports_city_night')
ADDON_BG_BASE = 28000
# The add-on's background ids: the first 400 from 28000, then (2026-12-05, the story premiums) on from 28500, past the
# music (hss_music: 28400 on). A picture keeps its id once given, as its place in ADDON_BACKGROUNDS does.
ADDON_BG_SPANS = ((ADDON_BG_BASE, 28400), (28500, 29100))
# place -> ((day, night, sunset) pictures, the words that name it). The first place whose words a line has wins on that
# line; the order puts the more particular places (locker room, ballroom) before the general ones (school, restaurant).
PLACES = {
    'plane': (('ch:bgz_romance_int_plane_charter_neutral',
               'ch:bgz_romance_int_plane_charter_neutral',
               'ch:bgz_romance_int_plane_charter_neutral'),
        r'airplane|\bplane\b|\bflight\b|first class|cockpit'),
    'airport': (('ch:bgz_romance_int_gate_airport_neutral',
                 'ch:bgz_romance_int_gate_airport_neutral',
                 'ch:bgz_romance_int_gate_airport_neutral'),
        r'airport|baggage claim|boarding gate'),
    'police': (('ch:bgz_romance_int_bullpen_police_neutral',
                'ch:bgz_romance_int_bullpen_police_neutral',
                'ch:bgz_romance_int_bullpen_police_neutral'),
        r'police station|precinct|interrogation|sheriff'),
    'courtroom': (('ch:bgz_romance_int_courtroom_austere_neutral',
                   'ch:bgz_romance_int_courtroom_austere_neutral',
                   'ch:bgz_romance_int_courtroom_austere_neutral'),
        r'courtroom|courthouse|\bjudge\b|witness stand'),
    'hospital': (('ch:bgz_romance_int_room_hospital_blue_day',
                  'ch:bgz_romance_int_room_hospital_blue_night',
                  'ch:bgz_romance_int_room_hospital_blue_day'),
        r'hospital|emergency room|hospital bed'),
    'cemetery': (('ch:bgz_romance_ext_graveyard_romantic_day',
                  'ch:bgz_romance_ext_graveyard_romantic_night',
                  'ch:bgz_romance_ext_graveyard_romantic_day'),
        r'cemetery|graveyard|tombstone|gravestone'),
    'farm': (('ch:bgz_romance_ext_farmhouse_fancy_day',
              'ch:bgz_romance_ext_barn_old_night',
              'ch:bgz_romance_ext_farmhouse_fancy_day'),
        r'\bfarm|pumpkin patch|corn maze|cornfield|scarecrow|orchard|apple picking|hay ?ride'),
    'barn': (('ch:bgz_romance_ext_barn_old_day',
              'ch:bgz_romance_ext_barn_old_night',
              'ch:bgz_romance_ext_barn_old_day'),
        r'hay ?bales?|hayloft|outside the barn'),
    'club_stage': (('ch:bgz_romance_int_club_comedy_neutral',
                    'ch:bgz_romance_int_club_comedy_neutral',
                    'ch:bgz_romance_int_club_comedy_neutral'),
        r'comedy club|open mic|jazz club|karaoke|\bvenue\b|\bgig\b'),
    'island': (('ch:bgz_romance_ext_grove_tropical_day',
                'ch:bgz_romance_ext_grove_tropical_night',
                'ch:bgz_romance_ext_grove_tropical_day'),
        r'island|luau|tiki|tropical|hawaii'),
    'bridal': (('ch:bgz_romance_int_room_living_bridal_day',
                'ch:bgz_romance_int_room_living_bridal_night',
                'ch:bgz_romance_int_room_living_bridal_day'),
        r'bridal|wedding dress'),
    'boutique': (('ch:bgz_romance_int_boutique_gown_day',
                  'ch:bgz_romance_int_boutique_gown_day',
                  'ch:bgz_romance_int_boutique_gown_day'),
        r'boutique|dress shop|dress(es)? shopping|fitting room|try(ing)? on dresses'),
    'wedding': (('ch:bgz_romance_ext_cliffs_wedding_blue_day',
                 'ch:bgz_romance_ext_cliffs_wedding_blue_night',
                 'ch:bgz_romance_ext_cliffs_wedding_blue_day'),
        r'wedding|\bchapel\b|\baltar\b|\bchurch\b'),
    'nightclub': (('ch:bgz_romance_int_nightclub_bar_neutral',
                   'ch:bgz_romance_int_nightclub_bar_neutral',
                   'ch:bgz_romance_int_nightclub_bar_neutral'),
        r'nightclub|night club|dance club|\bthe club\b'),
    'castle': (('ch:bgz_romance_ext_castle_french_day',
                'ch:bgz_romance_ext_castle_french_night',
                'ch:bgz_romance_ext_castle_french_day'),
        r'castle|palace|kingdom|throne room'),
    'mountain': (('ch:bgz_romance_ext_cliff_overlook_day',
                  'ch:bgz_romance_ext_cliff_overlook_night',
                  'ch:bgz_romance_ext_cliff_overlook_day'),
        r'mountain|\bhik(e|ing)\b|summit|cliff'),
    'treehouse': (('sd:0262', 'sd:0262', 'sd:0262'),
        r'tree ?house'),
    'santa': (('ch:bgz_romance_ext_santa_workshop_christmas_day',
               'ch:bgz_romance_ext_santa_workshop_christmas_day',
               'ch:bgz_romance_ext_santa_workshop_christmas_day'),
        r"santa's workshop|christmas (shop|store)|mall santa|\bsanta\b|\belves\b"),
    'limo': (('ch:bgz_romance_int_limo_fancy_neutral',
              'ch:bgz_romance_int_limo_fancy_neutral',
              'ch:bgz_romance_int_limo_fancy_neutral'),
        r'\blimo|limousine'),
    'cabin': (('ch:bgz_romance_int_cabin_cozy_day',
               'ch:bgz_romance_int_cabin_cozy_night',
               'ch:bgz_romance_int_cabin_cozy_day'),
        r'(?<!train )\bcabins?\b|\blodge\b|chalet'),
    'jungle': (('ch:bg_romance_ext_jungle_trail_day',
                'ch:bgz_romance_ext_jungle_trail_night',
                'ch:bg_romance_ext_jungle_trail_day'),
        r'jungle|rainforest|rain forest|waterfall'),
    'zoo': (('ch:bgz_romance_ext_zoo_habitat_day',
             'ch:bgz_romance_ext_zoo_habitat_night',
             'ch:bgz_romance_ext_zoo_habitat_day'),
        r'\bzoo\b|safari|animal shelter'),
    'maze': (('ch:bgz_romance_ext_maze_hedge_day',
              'ch:bgz_romance_ext_maze_hedge_night',
              'ch:bgz_romance_ext_maze_hedge_day'),
        r'hedge maze|\bmaze\b'),
    'boardwalk': (('ch:bgz_romance_ext_beach_boardwalk_day',
                   'ch:bgz_romance_ext_beach_boardwalk_night',
                   'ch:bgz_romance_ext_beach_boardwalk_day'),
        r'boardwalk(?! rides)|seaside|ice cream (stand|shop|truck)'),
    'diner': (('ch:bgz_romance_int_diner_50s_day',
               'ch:bgz_romance_int_diner_50s_night',
               'ch:bgz_romance_int_diner_50s_day'),
        r'\bdiner\b|milkshake|burger joint'),
    'pool_outdoor': (('ch:bgz_romance_ext_frat_backyard_pool_day',
                      'ch:bgz_romance_ext_frat_backyard_pool_night',
                      'ch:bgz_romance_ext_frat_backyard_pool_day'),
        r'pool party|poolside|by the pool|hot tub|jacuzzi'),
    'opera': (('ch:bgz_romance_int_house_opera_neutral',
               'ch:bgz_romance_int_house_opera_neutral',
               'ch:bgz_romance_int_house_opera_neutral'),
        r'broadway|opera|playhouse'),
    'pool': (('ch:bgz_romance_int_pool_indoor_day',
              'ch:bgz_romance_int_pool_indoor_night',
              'ch:bgz_romance_int_pool_indoor_day'),
        r'swimming pool|indoor pool|swim meet|diving board|\bpool\b(?! table| party| hall)'),
    'old_west': (('0004', '0004', '0004'),
        r'old west|wild west|cowboy town|ghost town|high noon'),
    'saloon': (('ch:bgz_romance_int_saloon_western_neutral',
                'ch:bgz_romance_int_saloon_western_neutral',
                'ch:bgz_romance_int_saloon_western_neutral'),
        r'saloon'),
    'stable': (('ch:bgz_romance_ext_paddock_horses_day',
                'ch:bgz_romance_ext_paddock_horses_night',
                'ch:bgz_romance_ext_paddock_horses_day'),
        r'stables?\b|\bbarn\b|horse(back)?\b|ranch|riding lesson|pumpkin patch|hay ?ride'),
    'vineyard': (('ch:bgz_romance_ext_vineyard_italian_day',
                  'ch:bgz_romance_ext_vineyard_greek_night',
                  'ch:bgz_romance_ext_vineyard_italian_day'),
        r'vineyard|winery|countryside'),
    'lab': (('ch:bgz_romance_int_classroom_science_day',
             'ch:bgz_romance_int_classroom_science_day',
             'ch:bgz_romance_int_classroom_science_day'),
        r'\blab\b|laboratory|bunsen|experiment|test tube'),
    'mall_inside': (('ch:bg_romance_int_concourse_galleria_mall_day',
                     'ch:bg_romance_int_concourse_galleria_mall_day',
                     'ch:bg_romance_int_concourse_galleria_mall_day'),
        r'\bmall\b|shopping|food court'),
    'marina': (('ch:bgz_romance_ext_marina_coastal_day',
                'ch:bgz_romance_ext_marina_coastal_night',
                'ch:bgz_romance_ext_marina_coastal_day'),
        r'marina|\bdock\b|\bpier\b|harbor|yacht club'),
    'boat': (('ch:bgz_romance_ext_deck_yacht_day',
              'ch:bgz_romance_ext_deck_yacht_night',
              'ch:bgz_romance_ext_deck_yacht_day'),
        r'sailboat|sailing|\byacht\b|on the boat|aboard|cruise ship|on deck'),
    'executive_office': (('ch:bgz_romance_int_office_corner_corporation_day',
                          'ch:bgz_romance_int_office_corner_corporation_night',
                          'ch:bgz_romance_int_office_corner_corporation_day'),
        r'\bceo\b|boardroom|headquarters|corporate office'),
    'train_station': (('ch:bgz_romance_ext_train_station_day',
                       'ch:bgz_romance_ext_train_station_night',
                       'ch:bgz_romance_ext_train_station_day'),
        r'train station|subway|on (a|the) train\b|train car\b'),
    'hotel_room': (('ch:bgz_romance_int_suite_dc_day',
                    'ch:bgz_romance_int_suite_dc_night',
                    'ch:bgz_romance_int_suite_dc_day'),
        r'hotel room|hotel suite'),
    'hotel': (('ch:bg_romance_int_hotel_lobby_neutral',
               'ch:bg_romance_int_hotel_lobby_neutral',
               'ch:bg_romance_int_hotel_lobby_neutral'),
        r'hotel|resort|check-in desk'),
    'forest': (('ch:bgz_romance_ext_forest_rocky_day',
                'ch:bgz_romance_ext_forest_rocky_night',
                'ch:bgz_romance_ext_forest_rocky_day'),
        r'\bwoods\b|forest|hiking trail|wilderness|campsite|\btent\b|camping|campfire|summer camp'),
    'snow': (('ch:bgz_romance_ext_resort_snow_day',
              'ch:bgz_romance_ext_resort_snow_night',
              'ch:bgz_romance_ext_resort_snow_day'),
        r'\bsnow|\bski(ing|s)?\b|slopes|sled|winter wonderland|igloo'),
    'cave': (('ch:bgz_romance_ext_cave_entrance_day',
              'ch:bgz_romance_ext_cave_entrance_night',
              'ch:bgz_romance_ext_cave_entrance_day'),
        r'\bcaves?\b|\bcavern\b|mine shaft'),
    'mansion': (('ch:bgz_romance_ext_estate_grand_day',
                 'ch:bgz_romance_ext_estate_grand_night',
                 'ch:bgz_romance_ext_estate_grand_day'),
        r'mansion|manor\b'),
    'ballroom': (('ch:bgz_romance_int_gala_formal_neutral',
                  'ch:bgz_romance_int_gala_formal_neutral',
                  'ch:bgz_romance_int_gala_formal_neutral'),
        r'ballroom|\bgala\b|banquet|cotillion|masquerade'),
    'bakery': (('ch:bgz_romance_int_bakery_cozy_day',
                'ch:bgz_romance_int_bakery_cozy_night',
                'ch:bgz_romance_int_bakery_cozy_day'),
        r'bakery|cupcake|pastr'),
    'flower_shop': (('ch:bgz_romance_int_shop_flower_neutral',
                     'ch:bgz_romance_int_shop_flower_neutral',
                     'ch:bgz_romance_int_shop_flower_neutral'),
        r'flower shop|florist'),
    'toy_store': (('ch:bgz_romance_int_store_animal_stuffed_neutral',
                   'ch:bgz_romance_int_store_animal_stuffed_neutral',
                   'ch:bgz_romance_int_store_animal_stuffed_neutral'),
        r'toy store|toy shop'),
    'gallery': (('ch:bgz_romance_int_foyer_gallery_neutral',
                 'ch:bgz_romance_int_foyer_gallery_neutral',
                 'ch:bgz_romance_int_foyer_gallery_neutral'),
        r'gallery|museum|exhibit|art show|art studio'),
    'dressing_room': (('ch:bgz_romance_int_room_backstage_neutral',
                       'ch:bgz_romance_int_room_backstage_neutral',
                       'ch:bgz_romance_int_room_backstage_neutral'),
        r'dressing room|backstage|green room|makeup chair'),
    'film_set': (('0125', '0125', '0125'),
        r'film set|movie set|film(ing)? studio|tv studio|soundstage|on set\b'),
    'holiday': (('ch:bg_romance_int_dorm_main_holiday_night',
                 'ch:bg_romance_int_dorm_main_holiday_night',
                 'ch:bg_romance_int_dorm_main_holiday_night'),
        r'christmas|holiday party|mistletoe|winter break'),
    'rooftop': (('ch:bgz_romance_ext_dorm_rooftop_day',
                 'ch:bg_romance_ext_dorm_rooftop_night',
                 'ch:bgz_romance_ext_dorm_rooftop_day'),
        r'rooftop|\broof\b'),
    'garden': (('ch:bgz_romance_ext_garden_flowers_day',
                'ch:bgz_romance_ext_garden_flowers_night',
                'ch:bgz_romance_ext_garden_flowers_day'),
        r'garden|greenhouse|botanical'),
    'golf': (('ch:bgz_romance_ext_golf_course_generic_day',
              'ch:bgz_romance_ext_golf_course_night',
              'ch:bgz_romance_ext_golf_course_generic_day'),
        r'\bgolf|country club'),
    'fair': (('ch:bgz_romance_ext_carnival_school_day',
              'ch:bgz_romance_ext_carnival_school_night',
              'ch:bgz_romance_ext_carnival_school_day'),
        r'amusement park|carnival|county fair|state fair|street fair|\bthe fair\b|fairground|ferris wheel|roller coaster|'
        r'theme park|boardwalk rides|frightland'),
    'haunted': (('ch:bgz_romance_ext_house_haunted_night',
                 'ch:bgz_romance_ext_house_haunted_night',
                 'ch:bgz_romance_ext_house_haunted_night'),
        r'haunted|spooky house|creepy house'),
    'college': (('ch:bgz_romance_ext_quad_college_day',
                 'ch:bgz_romance_ext_quad_college_night',
                 'ch:bgz_romance_ext_quad_college_day'),
        r'university|campus tour|college campus|college tour|\bdorms?\b'),
    'prison': (('ch:bgz_romance_int_cell_prison_neutral',
                'ch:bgz_romance_int_cell_prison_neutral',
                'ch:bgz_romance_int_cell_prison_neutral'),
        r'\bjail|prison|behind bars|jail cell'),
    'aquarium': (('ch:bgz_romance_int_aquarium_fancy_neutral',
                  'ch:bgz_romance_int_aquarium_fancy_neutral',
                  'ch:bgz_romance_int_aquarium_fancy_neutral'),
        r'aquarium|fish tank'),
    'security': (('ch:bgz_romance_int_lockup_security_neutral',
                  'ch:bgz_romance_int_lockup_security_neutral',
                  'ch:bgz_romance_int_lockup_security_neutral'),
        r'security (room|office|cameras?)|surveillance|control room'),
    'outdoor_stage': (('ch:bgz_romance_ext_fancy_garden_stage_night',) * 3,
        r'outdoor stage|open-air (?:stage|theater)'),
    'backstage': (('ch:bgz_romance_int_backstage_theatre_neutral',) * 3,
        r'\bbackstage\b'),
    'alley': (('ch:bgz_romance_ext_alley_school_day',) * 3,
        r"\balley\b|behind (?:the|Hearst(?: High)?'s) gym"),
    'campsite': (('ch:bgz_romance_ext_campsite_solo_day', 'ch:bgz_romance_ext_campsite_mountain_night',
                  'ch:bgz_romance_ext_campsite_solo_day'),
        r'campsite|campout|camp ?fire|bonfire|\btents?\b'),
    'robotics': (('ch:bgz_romance_int_arena_robot_neutral',) * 3,
        r'robotics club|battle ?bot arena|robot arena'),
    'computer_lab': (('ch:bgz_romance_int_lab_computer_neutral',) * 3,
        r'computer lab'),
    # (the rival school: only where narration puts the scene there, since the lines name Hearst all the time)
    'hearst_hallway': (('ch:bgz_romance_int_school_hallway_green_neutral',
                        'ch:bgz_romance_int_school_hallway_green_neutral',
                        'ch:bgz_romance_int_school_hallway_green_neutral'),
        r"Hearst(?: High)?'s (?:halls|hallways?|lockers)|(?:halls|hallways?) (?:of|at) Hearst"),
    'hearst_field': (('ch:bgz_romance_ext_field_football_school_generic_day',
                      'ch:bgz_romance_ext_school_field_night',
                      'ch:bgz_romance_ext_field_football_school_generic_day'),
        r"Hearst(?: High)?(?:'s)? football field|Hearst(?: High)?'s (?:field|stadium|bleachers)"),
    'hearst_front': (('ch:bg_romance_ext_campus_retro_day',
                      'ch:bg_romance_ext_campus_retro_night',
                      'ch:bg_romance_ext_campus_retro_day'),
        r"\bat Hearst\b|outside Hearst|(?:door|doors|steps|gates?) of Hearst|into Hearst|"
        r"Hearst(?: High)?'s (?:campus|front|gates?|parking lot)"),
    'empty_lot': (('ch:bgz_romance_ext_field_grassy_green_day',
                   'ch:bgz_romance_ext_field_grassy_green_day',
                   'ch:bgz_romance_ext_field_grassy_green_day'),
        r'\bempty lot\b'),
    'locker_room': (('ch:bgz_reg_modern_int_room_locker_neutral',
                     'ch:bgz_reg_modern_int_room_locker_neutral',
                     'ch:bgz_reg_modern_int_room_locker_neutral'),
        r'locker ?rooms?'),
    'hallway': (('ch:bgz_romance_int_school_hallway_neutral',
                 'ch:bgz_romance_int_school_hallway_neutral',
                 'ch:bgz_romance_int_school_hallway_neutral'),
        r'hallways?|halls?\b|lockers?'),
    'cafeteria': (('ch:bgz_romance_int_school_cafeteria_day',
                   'ch:bgz_romance_int_school_cafeteria_day',
                   'ch:bgz_romance_int_school_cafeteria_day'),
        r'cafeteria|lunch ?(room|line|table)|lunch\b'),
    'classroom': (('ch:bgz_romance_int_classroom_humanities_day',
                   'ch:bgz_romance_int_classroom_humanities_day',
                   'ch:bgz_romance_int_classroom_humanities_day'),
        r'class ?rooms?|in class\b|homeroom|lecture|chemistry|history class|science class'),
    'library': (('ch:bgz_romance_int_campus_library_day',
                 'ch:bgz_romance_int_campus_library_day',
                 'ch:bgz_romance_int_campus_library_day'),
        r'library|librar|study hall'),
    'gym': (('ch:bgz_reg_modern_int_gym_school_day',
             'ch:bg_reg_modern_int_gym_school_night',
             'ch:bgz_reg_modern_int_gym_school_day'),
        r'\bgym\b|gymnasium|basketball|pep rally|volleyball'),
    'field': (('ch:bgz_romance_ext_field_football_highschool_day',
               'ch:bg_romance_ext_field_football_highschool_night',
               'ch:bgz_romance_ext_field_football_highschool_day'),
        r'football field|football game|the field\b|stadium|end zone|soccer|touchdown|kickoff'),
    'track': (('ch:bg_romance_ext_field_football_highschool_day',
               'ch:bg_romance_ext_field_football_highschool_night',
               'ch:bg_romance_ext_field_football_highschool_day'),
        r'\btrack\b(?! of)|starting line|finish line|marathon|relay race|track meet'),
    'auditorium': (('ch:bgz_romance_int_school_auditorium_podium_generic_neutral',
                    'ch:bgz_romance_int_school_auditorium_podium_generic_neutral',
                    'ch:bgz_romance_int_school_auditorium_podium_generic_neutral'),
        r'auditorium|stage\b|rehearsal|audition|the play\b|musical|talent show|spotlight'),
    'band_room': (('ch:bgz_romance_int_classroom_band_day',
                   'ch:bgz_romance_int_classroom_band_night',
                   'ch:bgz_romance_int_classroom_band_day'),
        r'band room|music room|band practice|orchestra'),
    'office': (('ch:bgz_romance_int_office_generic_neutral',
                'ch:bgz_romance_int_office_generic_neutral',
                'ch:bgz_romance_int_office_generic_neutral'),
        r"principal|office\b|detention|dean'?s"),
    'nurse': (('ch:bgz_romance_int_office_nurse_school_neutral',
               'ch:bgz_romance_int_office_nurse_school_neutral',
               'ch:bgz_romance_int_office_nurse_school_neutral'),
        r'\bnurse'),
    'weight_room': (('ch:bgz_romance_int_gym_workout_tigers_day',
                     'ch:bgz_romance_int_gym_workout_tigers_night',
                     'ch:bgz_romance_int_gym_workout_tigers_day'),
        r'weight room|weights\b|workout|work out'),
    # (at night, Berry High's front: Choices has no night courtyard, and its night quad is a college's; owner,
    # 2026-12-04, on The Showdown's "back on campus")
    'quad': (('ch:bg_romance_ext_school_courtyard_day',
              'ch:bg_romance_ext_campus_modern_night',
              'ch:bg_romance_ext_school_courtyard_day'),
        r'\bquad\b|courtyard|campus|school grounds'),
    'school_front': (('ch:bgz_romance_ext_campus_modern_day',
                      'ch:bg_romance_ext_campus_modern_night',
                      'ch:bgz_romance_ext_campus_modern_day'),
        r'school (entrance|steps|gate)|front of (the )?school|bus\b|drop-off'),
    'parking_lot': (('ch:bgz_romance_ext_lot_parking_day',
                     'ch:bgz_romance_ext_lot_parking_night',
                     'ch:bgz_romance_ext_lot_parking_day'),
        r'parking lot|parking'),
    'dance': (('ch:bgz_romance_int_gym_homecoming_night',
               'ch:bgz_romance_int_gym_homecoming_night',
               'ch:bgz_romance_int_gym_homecoming_night'),
        r'\bdance floor|\bthe dance\b|\bprom\b|homecoming dance|\bformal\b|\bdj\b'),
    'party': (('ch:bgz_romance_int_house_party_generic_neutral', 'ch:bg_romance_int_party_ambience_night',
               'ch:bgz_romance_int_house_party_generic_neutral'),
        r'\bthe party\b|party room|house party|frat party'),
    'restaurant': (('ch:bgz_romance_int_restaurant_upscale_neutral',
                    'ch:bg_romance_int_restaurant_upscale_night',
                    'ch:bgz_romance_int_restaurant_upscale_neutral'),
        r'restaurant|dinner|candlelit'),
    'pizza': (('ch:bgz_romance_int_restaurant_pizza_generic_neutral',
               'ch:bgz_romance_int_restaurant_pizza_generic_neutral',
               'ch:bgz_romance_int_restaurant_pizza_generic_neutral'),
        r'pizza|burger|fast food|snack'),
    'cafe': (('ch:bgz_romance_int_coffee_shop_day',
              'ch:bgz_romance_int_coffee_shop_night',
              'ch:bgz_romance_int_coffee_shop_day'),
        r'coffee|caf[eé]\b|latte|smoothie'),
    'movies': (('ch:bgz_romance_int_theater_movie_neutral',
                'ch:bgz_romance_int_theater_movie_neutral',
                'ch:bgz_romance_int_theater_movie_neutral'),
        r'movie theater|cinema|the movies\b|a movie\b|film screening'),
    'mall': (('ch:bg_romance_int_concourse_galleria_mall_day',
              'ch:bg_romance_int_concourse_galleria_mall_day',
              'ch:bg_romance_int_concourse_galleria_mall_day'),
        r'mall entrance|outside the mall|mall parking'),
    'store': (('ch:bgz_flat_int_store_convenience_modern_clean_neutral',
               'ch:bgz_flat_int_store_convenience_modern_clean_neutral',
               'ch:bgz_flat_int_store_convenience_modern_clean_neutral'),
        r'\bstore\b|\bshop\b|counter\b|cashier'),
    'beach': (('ch:bg_romance_ext_beach_island_day',
               'ch:bgz_romance_ext_beach_island_night',
               'ch:bg_romance_ext_beach_island_day'),
        r'beach|ocean|surf|waves\b|sand\b|boardwalk'),
    'park': (('ch:bgz_romance_ext_campus_park_day',
              'ch:bgz_romance_ext_campus_park_night',
              'ch:bgz_romance_ext_campus_park_day'),
        r'\bpark\b|picnic|fountain'),
    'lake': (('ch:bgz_romance_ext_docks_lake_day',
              'ch:bgz_romance_ext_docks_lake_night',
              'ch:bgz_romance_ext_docks_lake_day'),
        r'\blake\b|\briver'),
    'skate_park': (('ch:bgz_flat_ext_park_skate_ramps_graffiti_day',
                    'ch:bgz_flat_ext_park_skate_ramps_graffiti_day',
                    'ch:bgz_flat_ext_park_skate_ramps_graffiti_day'),
        r'skate ?park|skateboard|half-?pipe'),
    'city': (('ch:bg_romance_ext_downtown_sf_day',
              'ch:bgz_romance_ext_downtown_sf_night',
              'ch:bg_romance_ext_downtown_sf_day'),
        r'\bcity\b|downtown|skyscraper|new york|hollywood'),
    'street': (('ch:bg_romance_ext_town_center_day',
                'ch:bg_romance_ext_town_center_night',
                'ch:bg_romance_ext_town_center_day'),
        r'\bstreet\b|sidewalk|neighborhood|walk home|walking home'),
    'car': (('ch:bg_romance_int_car_highway_day',
             'ch:bg_romance_int_car_parked_night',
             'ch:bg_romance_int_car_highway_day'),
        r'\bis driving|driving (you|us|down|along)|road trip|backseat|back seat|passenger seat|behind the wheel|in the car\b'),
    'bedroom': (('ch:bgz_romance_int_dorm_bedroom_day',
                 'ch:bgz_romance_int_dorm_bedroom_night',
                 'ch:bgz_romance_int_dorm_bedroom_day'),
        r'bedroom|your room\b|her room\b|his room\b|sleepover|slumber party|\bwake up\b|\bwoke up\b|out of bed'),
    'house': (('ch:bgz_romance_ext_house_suburban_day',
               'ch:bgz_romance_ext_house_suburban_night',
               'ch:bgz_romance_ext_house_suburban_day'),
        r"\bhouse\b|\bhome\b|front door|your door\b|porch|'s place\b"),
    'backyard': (('ch:bgz_romance_ext_backyard_shed_day',
                  'ch:bgz_romance_ext_backyard_shed_night',
                  'ch:bgz_romance_ext_backyard_shed_day'),
        r'backyard|back yard|barbecue|bbq'),
    'kitchen': (('ch:bgz_romance_int_kitchen_country_day',
                 'ch:bgz_romance_int_kitchen_country_night',
                 'ch:bgz_romance_int_kitchen_country_day'),
        r'kitchen|dining room|family dinner|thanksgiving'),
    'rec_room': (('ch:bg_half_modern_int_gameroom_hotel_neutral',
                  'ch:bg_half_modern_int_gameroom_hotel_neutral',
                  'ch:bg_half_modern_int_gameroom_hotel_neutral'),
        r'game room|rec room|ping[- ]pong|pool table|living room|basement|couch|sofa'),
    'arcade': (('ch:bg_romance_int_roller_arcade_night',
                'ch:bg_romance_int_roller_arcade_night',
                'ch:bg_romance_int_roller_arcade_night'),
        r'arcade|video game'),
    'garage': (('ch:bgz_romance_ext_garage_auto_day',
                'ch:bgz_romance_ext_garage_auto_night',
                'ch:bgz_romance_ext_garage_auto_day'),
        r'garage|auto shop|mechanic|engine\b'),
    'bus_stop': (('ch:bgz_romance_int_bus_school_day',
                  'ch:bgz_romance_int_bus_school_day',
                  'ch:bgz_romance_int_bus_school_day'),
        r'bus stop'),
    'restroom': (('ch:bgz_romance_int_bathroom_neutral',
                  'ch:bgz_romance_int_bathroom_neutral',
                  'ch:bgz_romance_int_bathroom_neutral'),
        r'restroom|bathroom|mirror\b'),
}
# The places a scene's narration alone can set: a line naming a college or a jail is talk, not where the scene is (a
# 2026-11-30 sample of lines-chosen places like these was mostly wrong).
NARRATION_ONLY = frozenset(('airport', 'aquarium', 'bakery', 'ballroom', 'barn', 'boardwalk', 'boat', 'boutique',
                              'hearst_front', 'hearst_hallway', 'hearst_field', 'empty_lot', 'campsite', 'alley', 'outdoor_stage', 'backstage',
                              'bridal', 'cabin', 'castle', 'cave', 'cemetery', 'club_stage', 'college', 'courtroom',
                              'diner', 'dressing_room', 'executive_office', 'fair', 'farm', 'film_set',
                              'flower_shop', 'forest', 'gallery', 'garden', 'golf', 'haunted', 'holiday', 'hospital',
                              'hotel', 'hotel_room', 'island', 'jungle', 'lab', 'limo', 'mall_inside', 'mansion',
                              'marina', 'maze', 'mountain', 'nightclub', 'old_west', 'opera', 'plane', 'police',
                              'pool', 'pool_outdoor', 'prison', 'rooftop', 'saloon', 'santa', 'security', 'snow',
                              'stable', 'toy_store', 'train_station', 'treehouse', 'vineyard', 'wedding', 'zoo'))
# Without the add-on: SHS's shared bank's pictures for the places it has.
BANK = {
    'locker_room': (1066, 1067, 1068),
    'hallway': (1111, 1112, 1113),
    'cafeteria': (1030, 1031, 1032),
    'classroom': (1033, 1034, 1035),
    'library': (1063, 1064, 1065),
    'gym': (1054, 1055, 1056),
    'field': (1051, 1052, 1053),
    'track': (1129, 1130, 1131),
    'auditorium': (1117, 1120, 1120),
    'band_room': (1075, 1075, 1075),
    'office': (1087, 1088, 1089),
    'nurse': (1084, 1085, 1086),
    'weight_room': (1138, 1138, 1138),
    'quad': (1105, 1106, 1107),
    'school_front': (1108, 1109, 1110),
    'parking_lot': (1090, 1091, 1092),
    'dance': (1036, 1039, 1036),
    'party': (1036, 1039, 1036),
    'restaurant': (1096, 1097, 1098),
    'pizza': (1093, 1094, 1095),
    'cafe': (1093, 1094, 1095),
    'movies': (1126, 1126, 1126),
    'mall': (1072, 1073, 1074),
    'store': (1123, 1123, 1123),
    'beach': (1012, 1013, 1014),
    'park': (1069, 1070, 1071),
    'lake': (1060, 1061, 1062),
    'skate_park': (1114, 1115, 1116),
    'city': (1135, 1136, 1137),
    'street': (1078, 1079, 1080),
    'car': (1042, 1043, 1044),
    'bedroom': (1018, 1019, 1020),
    'house': (1057, 1058, 1059),
    'backyard': (1009, 1010, 1011),
    'kitchen': (1048, 1049, 1050),
    'rec_room': (1045, 1045, 1045),
    'arcade': (1000, 1003, 1003),
    'garage': (1006, 1007, 1008),
    'bus_stop': (1024, 1025, 1026),
    'restroom': (1099, 1102, 1102),
}
TIMES = (('night', r'\bnight\b|tonight|midnight|\bdark\b|stars\b|moonlight|late at night|evening'),
         ('sunset', r'sunset|sundown|dusk|golden hour|sun sets|setting sun'))
_PLACE_RE = {place: re.compile(words, re.I) for place, (_, words) in PLACES.items()}
_TIME_RE = [(time, re.compile(words, re.I)) for time, words in TIMES]
_VARIANT = {'day': 0, 'night': 1, 'sunset': 2}


def place_in(text, lines=False, addon=True):
    """The first place `text` names (PLACES' order breaks a tie at the same spot), or None. `lines`: a line's, which
    can't name a NARRATION_ONLY place; `addon` False: the bank's places only."""
    best = None
    for place, pattern in _PLACE_RE.items():
        if (lines and place in NARRATION_ONLY) or (not addon and place not in BANK):
            continue
        m = pattern.search(text)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), place)
    return best[1] if best else None


def time_in(texts):
    for time, pattern in _TIME_RE:
        if any(pattern.search(t) for t in texts):
            return time
    return 'day'


SETTING_LINES = 2          # (a scene's first narration lines say where it is; a later one's place is where it goes)


def choose(narration, lines, title='', addon=True):
    """(place, time, how) for a scene: the first place its first SETTING_LINES narration lines name, else the place its
    lines (and its quest's title) name most (NARRATION_ONLY's left out), else DEFAULT_PLACE; how says which
    ('narration', 'lines', 'default'). `addon` False: the bank's places only (an episode built without the add-on)."""
    for text in narration[:SETTING_LINES]:
        place = place_in(text, addon=addon)
        if place:
            return place, time_in(narration + lines), 'narration'
    counts = {}
    for text in list(lines) + ([title] if title else []):
        place = place_in(text, lines=True, addon=addon)
        if place:
            counts[place] = counts.get(place, 0) + 1
    if counts:
        return max(counts, key=lambda p: (counts[p], -list(PLACES).index(p))), time_in(narration + lines), 'lines'
    return DEFAULT_PLACE, time_in(narration + lines), 'default'


def resource_id(picture):
    """A picture's resource id: a bank id as it is, an add-on background at its add-on id."""
    return picture if isinstance(picture, int) else addon_id(ADDON_BACKGROUNDS.index(picture))


def addon_id(k):
    """The add-on resource id of ADDON_BACKGROUNDS[k]: its place in the spans, in order."""
    for first, end in ADDON_BG_SPANS:
        if k < end - first:
            return first + k
        k -= end - first
    raise ValueError('the add-on background spans are full')


def bank_id(place, time='day', addon=True):
    """The resource id of `place`'s picture at `time`: the add-on's, or (`addon` False) the shared bank's."""
    return resource_id((PLACES[place][0] if addon else BANK[place])[_VARIANT[time]])


def addon_backgrounds():
    """{add-on resource id: picture} for every background the add-on carries."""
    return {addon_id(k): n for k, n in enumerate(ADDON_BACKGROUNDS)}


def overrides(path=OVERRIDES_FILE):
    """{`chain/scene`: place or resource id} from the reviewed overrides file (missing: none)."""
    path = Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
