"""shshd-runtime: the words Endless Word Grid and Memory deal (arcade.py; ROADMAP 3.81): plain words by theme, each theme with
a heading of our own (two short lines at most: a longer one runs off the grid's screen; none names one of its words). Some are ordinary words the
stories' own grids use, the rest are new (owner, 2026-12-25); no story's text is here, so the games need no episode
installed.

A word is 3 to 8 letters (one must fit a 4 x 4 grid, two a 5 x 5), is in one theme only, and doesn't read
the same backwards (a grid would hold it twice)."""

_THEMES = (
    ('Make some\nnoise!',
     'band bass beat chord drum encore guitar horn jazz lyrics melody notes opera piano rhythm singer song '
     'speaker studio tempo tuba violin volume chorus'),
    ('Hit the\nfloor!',
     'boogie bounce conga dance disco groove hustle mambo mosh prom salsa samba shimmy shuffle slide spin step '
     'swing tango twirl twist waltz sway'),
    ('Off to\nclass!',
     'algebra binder campus chalk degree desk diploma essay exam grade history homework lesson locker math '
     'notebook pencil physics quiz recess ruler science teacher tutor'),
    ("What's\nfor lunch?",
     'bacon bagel burger burrito cheese chicken chips fries ketchup lasagna mustard noodles onion pasta pickle '
     'pizza salad sandwich soup steak sushi taco waffle'),
    ('Sweet\ntreats!',
     'brownie cake candy caramel cherry cookies cream cupcake donut frosting fudge honey icing jelly mint '
     'muffin pancake pudding sprinkle sundae syrup toffee vanilla'),
    ('Go, team,\ngo!',
     'ball captain catch champion coach defense dribble field goal helmet hockey huddle jersey kick league '
     'pitch referee rugby score soccer sprint stadium tackle tennis trophy'),
    ('Shred\nit!',
     'airborne axle balance board curb deck fakie flip grind grip halfpipe helipad jump kneepad landing ollie '
     'rail ramp skate stunt trick wheels'),
    ('The big\nnight out!',
     'bouquet charm crush cuddle date dinner flirt flowers handsome heart hug kiss letter love movie perfume '
     'poem romance roses smile smitten sweetie wink'),
    ('Looking\ngood!',
     'belt blazer boots bracelet button collar costume denim dress earrings fashion glitter hoodie jacket '
     'jeans lace necklace ruffles scarf shoes skirt sneakers style sweater tuxedo zipper'),
    ('Lights!\nCamera!',
     'actor audition cast cinema curtain director drama extra film makeup popcorn premiere prop rehearse scene '
     'screen script sequel spot stage theater trailer villain'),
    ('Into\nthe wild!',
     'backpack bonfire cabin camp canoe canyon compass creek explore fern forest hiking lake lantern mountain '
     'river squirrel tent trail tree valley waterway woods'),
    ('Beach day!',
     'anchor bikini coral dolphin island lagoon lifeboat lotion ocean palm pier reef sailboat sand seagull '
     'shark shell shore snorkel starfish sunburn surf towel wave'),
    ('Animal\ncrackers',
     'badger beaver bunny camel cheetah dragon eagle elephant ferret giraffe hamster kitten koala lizard '
     'monkey otter panda parrot penguin pony puppy raccoon tiger turtle walrus zebra'),
    ('Who goes\nthere?',
     'candle cavern cobweb coffin crypt fangs fright ghost ghoul goblin haunted monster moon mummy phantom '
     'potion pumpkin scream shadow skeleton spooky vampire witch wizard zombie'),
    ('Solve the\nmystery!',
     'alibi clues code culprit decoy evidence footstep hidden hunch motive proof question riddle safe search '
     'secret snoop sneaky spy stealth suspect trap vault witness'),
    ('Start your\nengines!',
     'brakes bumper cruise detour diesel drive engine garage gears highway hubcap license motor pedal race '
     'road speed taxi tires traffic truck turbo vehicle'),
    ("Let's\ncelebrate!",
     'balloon birthday cards confetti crowd dessert festive friends games gifts guests host invite laugh '
     'lights limbo music party pinata present ribbon streamer surprise toast'),
    ('Lost in\nspace!',
     'alien asteroid comet cosmic crater earth eclipse galaxy gravity launch lunar mars meteor nebula orbit '
     'planet robot rocket rover saturn shuttle star universe venus'),
    ('Game on!',
     'arcade avatar badge bonus boss combo dungeon handheld joystick keyboard loot pixel player portal power '
     'puzzle quest reset respawn upgrade victory virtual'),
    ('Check the\nweather!',
     'blizzard breeze chilly cloud drizzle flood foggy frost hail humid icicle mist puddle rain rainbow sleet '
     'snow storm summer sunny thunder tornado umbrella windy'),
    ('Around\nthe house',
     'attic basement blanket broom carpet chimney closet couch cushion doorbell drawer fridge hallway kitchen '
     'laundry mirror oven pillow porch shower sink sofa stairs table window'),
    ('Pack your\nbags!',
     'airport atlas border camera cruiser desert ferry flight hotel journey landmark luggage map museum '
     'passport pyramid safari souvenir subway temple ticket tourist train travel voyage'),
    ('True\ncolors!',
     'amber aqua black blue bronze brown crimson gold green indigo ivory lavender lilac maroon navy ochre '
     'olive orange peach pink purple scarlet silver teal violet yellow'),
    ('Green\nthumbs',
     'acorn bamboo beetle blossom cactus clover daisy fountain garden gnome grass hedge ladybug lawn leaf '
     'maple moss orchid petal seeds shovel sprout stem tulip vine'),
    ("Don't get\ncaught!",
     'avoid blend cover crawl creep crouch dash disguise dodge duck elude escape evade flee hide lurk quiet '
     'shelter silent sneak tiptoe vanish'),
    ('Work up\na sweat!',
     'aerobics bench biceps climb crunch cycle dumbbell energy fitness gym jogging lift lunge muscle paddle '
     'pushup relay row run squat stretch swim warmup weights workout yoga'),
    ('Works\nof art',
     'artist brush canvas clay collage crayon doodle draw easel frame gallery glue marker mural origami paint '
     'palette portrait poster pottery scissors sculptor sketch stencil'),
    ('Once upon\na time...',
     'armor arrow beast castle crown fable fairy giant hero king knight legend magic maiden moat ogre palace '
     'prince queen quill sword throne treasure unicorn'),
)
THEMES = tuple((heading, tuple(words.split())) for heading, words in _THEMES)

# Endless Thought Bubbles' packs: a target's word, then the bubbles that mean the same. No word is in two packs.
_SYNONYMS = (
    ('Happy', 'cheerful glad joyful merry pleased delighted'),
    ('Sad', 'gloomy unhappy tearful downcast blue miserable'),
    ('Angry', 'furious irate livid enraged mad outraged'),
    ('Scared', 'afraid frightened terrified fearful spooked alarmed'),
    ('Tired', 'sleepy weary exhausted drowsy drained worn'),
    ('Smart', 'clever bright brainy intelligent wise sharp'),
    ('Funny', 'hilarious comical amusing humorous witty silly'),
    ('Brave', 'bold daring fearless heroic valiant gutsy'),
    ('Fast', 'quick speedy rapid swift hasty brisk'),
    ('Slow', 'sluggish leisurely unhurried gradual plodding lagging'),
    ('Big', 'huge giant enormous massive colossal large'),
    ('Small', 'tiny little miniature petite teeny minute'),
    ('Loud', 'noisy blaring booming deafening thunderous roaring'),
    ('Quiet', 'silent hushed muted soundless still whispered'),
    ('Pretty', 'beautiful lovely gorgeous attractive stunning cute'),
    ('Ugly', 'hideous unsightly grotesque unattractive ghastly homely'),
    ('Rich', 'wealthy loaded affluent moneyed prosperous flush'),
    ('Poor', 'broke penniless needy destitute bankrupt strapped'),
    ('Strong', 'powerful mighty muscular sturdy tough brawny'),
    ('Weak', 'feeble frail puny flimsy fragile delicate'),
    ('Easy', 'simple effortless basic painless breezy straightforward'),
    ('Hard', 'difficult tricky challenging demanding grueling tough-going'),
    ('Kind', 'caring gentle considerate thoughtful warm generous'),
    ('Mean', 'cruel nasty spiteful unkind hurtful vicious'),
    ('Weird', 'strange odd bizarre peculiar freaky curious'),
    ('Normal', 'ordinary usual regular typical standard average'),
    ('Famous', 'renowned celebrated well-known legendary popular notable'),
    ('Secret', 'hidden private confidential covert undercover classified'),
    ('Clean', 'spotless tidy washed immaculate scrubbed neat'),
    ('Dirty', 'filthy grimy muddy grubby stained messy'),
    ('Cold', 'chilly freezing icy frosty frigid wintry'),
    ('Hot', 'boiling scorching sizzling steamy blazing roasting'),
    ('Shy', 'timid bashful reserved withdrawn sheepish retiring'),
    ('Proud', 'boastful arrogant conceited smug vain haughty'),
    ('Boring', 'dull tedious dreary tiresome bland monotonous'),
    ('Exciting', 'thrilling electrifying gripping rousing sensational action-packed'),
    ('Friend', 'pal buddy chum bestie companion mate'),
    ('Enemy', 'rival foe nemesis opponent adversary archrival'),
    ('Begin', 'start launch commence initiate open kick-off'),
    ('End', 'finish conclude stop cease complete wrap-up'),
)
SYNONYMS = tuple((word, tuple(words.split())) for word, words in _SYNONYMS)
