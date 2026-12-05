# Coding standards: OCR, templates and assets

For code that reads the screen: OCR classes (`Ocr`, `Digit`, `DigitCounter` and their subclasses), template matching, colour checks, and the asset images behind them.

### An OCR fix lives in the subclass's `pre_process` or `after_process`

The model and `Ocr.ocr()` are shared by every reader. A reader that misreads overrides its own hooks: `pre_process` turns the RGB crop into black text on white, uint8, and `after_process` cleans the string. A misread the model makes on a known pattern gets a targeted rule in `after_process`, like the `endswith('580')` fix in `module/tactical/tactical_class.py`. Tuning a preprocessing step until one screenshot passes is refused: "预处理成白底黑字之后，再调什么什么，让某个图片测试通过没有意义" ("converting to black-on-white and then tweaking this and that until some image passes is meaningless"). Extra letters the model should read, such as `LV`, go in the subclass's alphabet, as `MeowfficerLevelOcr` does, never in `Digit`'s.

Source: [#5038](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5038#issuecomment-3210105111); commit `ceb49fcb1` (JP `L` added to the shared `Digit` alphabet) and its revert `1d5d461b5`; `module/meowfficer/enhance.py` `MeowfficerLevelOcr`; `module/ocr/ocr.py` L60–80.

### A reader that finds nothing returns the empty value, not an exception

OCR runs inside loops on every screenshot, often on a screen still animating. A `pre_process` that cannot find its text returns a 1×1 white image, which the model reads as `''` and a `Digit` as 0; a counter returns `(0, 0, 0)`. Callers already treat those as "not read".

Source: `module/combat/level.py` `LevelOcr.pre_process`, `module/ocr/ocr.py` L156 and L201–202.

### Fixed content is matched by template, not read by OCR

Text that never changes (a title, a button, a fixed label) is a template asset: matching is faster and does not misread. OCR is for values: numbers, timers, names that vary.

Source: [#5433](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5433) ("不接受使用ocr识别静态固定内容", "using OCR to recognize static, fixed content is not accepted"), [#6159](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6159#discussion_r4582971182), [#5731](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5731#issuecomment-4726065792), [#6088](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6088).

### An OCR area is an asset, cropped to the text, and read in one batch

The area comes from an asset or a `ButtonGrid`, not from coordinates in code or an i18n file read at run time, and ends where the text ends: background costs OCR time. Several areas are read in one `ocr()` call over a list of buttons, not one call per area in a loop. Crop once into a variable outside a loop, and reuse an existing OCR object for the same area.

Source: [#6219](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6219#discussion_r4787700874), [#6219](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6219#discussion_r4800960330), [#4267](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4267#discussion_r1795493487), [#5176](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5176#issuecomment-3351614241), [#3086](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3086#discussion_r1435171184).

### OCR text is parsed defensively, never fuzzy-matched

Game terms that differ by one character (小型/中型/大型) make string similarity meaningless, so a result is compared exactly or parsed with a regex, and `int()`, indexing and date construction are guarded.

Source: [#4416](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4416#issuecomment-2527633059), [#5161](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5161#discussion_r2386267087), [#5660](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5660#discussion_r3217121004).

### A decision on pixels uses averages and the luma channel, not a single min or max

Anti-aliasing blurs glyph edges, and backgrounds behind the text (ship portraits, animated scenes) vary: one pixel's min or max swings with both. New code locates text with `cv2.reduce` averages along an axis, a morphological closing, or `cv2.threshold`, on the `rgb2luma` channel, and crops with `crop()`. A template is a luma image, not a binarised one. Change the colour a check looks for before its threshold. Older code, such as the non-JP branch of `LevelOcr.pre_process`, still uses `.max(axis=0)`; reviewers apply this to new code.

Source: [#5731](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5731#discussion_r3443676612) ("不能使用 min max，字体可能因为抗锯齿而变得模糊"), [#5669](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5669#issuecomment-4472293593), [#5161](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5161#discussion_r2386259839), [#4352](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4352#discussion_r1828674564).

### JP digit crops get a white margin

The `azur_lane_jp` model misreads text cut tight at the edges: JP readers pad with `cv2.copyMakeBorder(image, 2, 2, 2, 2, cv2.BORDER_CONSTANT, value=(255, 255, 255))` or `np.pad(..., constant_values=255)`.

Source: `module/combat/level.py` `LevelOcr.pre_process`, `module/island/transport.py` L172–176, `module/island_handler/recipe.py` L102.

### A template is cropped to what makes it unique

Only the distinctive part: the arrow without its circle, the eyes rather than the face, the pattern rather than small text, never a whole button where a red dot may appear. A template that takes in background stops matching when the background changes. A button also needs a safe area to click.

Source: [#3144](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3144#discussion_r1333482407), [#3520](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3520#discussion_r1515802951), [#3837](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3837#discussion_r1623496520), [#4272](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4272#discussion_r1797408689), [#5081](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5081#discussion_r2307839236), [#4180](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4180#discussion_r1758142893), [#4300](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4300#issuecomment-2422842548), [#3476](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3476#issuecomment-1929147684).

### Asset images are 1280×720 RGB PNG, through `image_fixup`

An asset is cut from a 1280×720 screenshot with `dev_tools/relative_crop.py` or as the module's other assets were, saved as 24-bit RGB (never indexed or 8-bit), and passed through `image_fixup(file)`; `button_extract` then regenerates `assets.py`.

Source: [#3520](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3520#issuecomment-2043315860), [#4742](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4742), [#4933](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4933#issuecomment-3051048613), [#4849](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4849#issuecomment-2919806802), [#5561](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5561), [#5854](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5854#issuecomment-5178245120).

### Assets across servers: share the identical, leave the gaps visible

An asset that looks the same on every server is copied to all of them. One that differs is left missing on servers nobody has adapted, and the code skips those servers at run time: a placeholder copied from another server hides what is missing. A server variant of a screen gets a second asset (`AUTO_SEARCH_TITLE2`) handled beside the first, rather than replacing it. Long-lived shared assets (`GET_SHIP`, past event maps) are not changed without broad testing.

Source: [#5507](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5507), [#2679](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/2679), [#6014](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6014#issuecomment-5847607313), [#5776](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/5776), [#6122](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6122#issuecomment-6667131111), [#6084](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/6084#issuecomment-6421349201), [#3560](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/3560), [#4293](https://github.com/LmeSzinc/AzurLaneAutoScript/pull/4293#issuecomment-2419094908).
