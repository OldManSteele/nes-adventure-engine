#ifndef POOL_H
#define POOL_H
/* Structure-of-arrays pools (design 3.2, task 2.2).
 * A pool of N entries stores each field in its own byte array, so cc65 can index every field with one
 * `lda array,x`. An entry is addressed by an 8-bit index, so a pool has 1 to 255 entries.
 *
 * Example:
 *   #define ENEMY_COUNT  5
 *   #define ENEMY_BUDGET 15
 *   POOL_U8(enemy, ENEMY_COUNT, x);            -> unsigned char enemy_x[ENEMY_COUNT];
 *   POOL_U8(enemy, ENEMY_COUNT, y);
 *   POOL_U16(enemy, ENEMY_COUNT, timer);       -> enemy_timer_lo[] and enemy_timer_hi[]
 *   POOL_ASSERT(enemy, ENEMY_COUNT, ENEMY_BUDGET,
 *               sizeof(enemy_x) + sizeof(enemy_y) + sizeof(enemy_timer_lo) + sizeof(enemy_timer_hi));
 *
 * POOL_ASSERT stops the build if the declared fields take more than the budget or the count does not fit
 * an 8-bit index. */
/* Compile-time checks. cc65 cannot use a ?: expression or a comparison in an array size (a comparison of
 * constants also raises the const-comparison warning, which the build treats as an error), so these use
 * subtraction: the typedef is an array of size (b - a + 1), which is 1 or more only while a <= b.
 * A size of 0 or less stops the build with "Size of array 'static_assert_<tag>' is invalid". */
#define STATIC_ASSERT_LE(a, b, tag) typedef char static_assert_##tag[(b) - (a) + 1]
#define STATIC_ASSERT_EQ(a, b, tag) STATIC_ASSERT_LE(a, b, tag##_hi); STATIC_ASSERT_LE(b, a, tag##_lo)
#define POOL_U8(pool, count, field)   unsigned char pool##_##field[count]
#define POOL_U16(pool, count, field)  unsigned char pool##_##field##_lo[count]; unsigned char pool##_##field##_hi[count]
#define POOL_ASSERT(pool, count, budget_bytes, total_bytes) \
    STATIC_ASSERT_LE(1, count, pool##_count_at_least_1); \
    STATIC_ASSERT_LE(count, 255, pool##_count_at_most_255); \
    STATIC_ASSERT_LE(total_bytes, budget_bytes, pool##_size)
#endif
